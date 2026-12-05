"""Run the 46 shared eval questions through the full pipeline and save metrics.

python -m sql_generation.run_batch                      # all 46, needs Gemini + Postgres
python -m sql_generation.run_batch --split sample --limit 5
python -m sql_generation.run_batch --dry                # no API key / DB needed (plumbing test)
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from schema_retrieval import retrieve

from .baseline import answer_baseline
from .engine import TextToSQLEngine
from .models import Attempt, LLMResponse, SQLResult
from .pipeline import answer_question, retrieve_full_schema

PKG_DIR = Path(__file__).resolve().parent
DATA_DIR = PKG_DIR.parent / "schema_retrieval" / "data"
DEFAULT_OUT = PKG_DIR / "eval" / "results.json"


# ---------- dry-run fakes (so the runner can be tested offline) ----------
class ReplayLLM:
    """Returns the verified reference SQL for sample questions, else a placeholder."""

    def __init__(self, examples: list[dict]):
        self.by_q = {e["question"]: e["sql"] for e in examples}

    def generate(self, system: str, prompt: str) -> LLMResponse:
        sql = "SELECT 1 AS placeholder"
        for q, ref in self.by_q.items():
            if f"## Question\n{q}" in prompt:
                sql = ref
                break
        return LLMResponse(f"```sql\n{sql}\n```", prompt_tokens=len(prompt) // 4, output_tokens=50)


class NullExecutor:
    def dry_run(self, sql: str) -> None:
        return None

    def execute(self, sql: str, max_rows: int = 1000):
        return ["placeholder"], [[1]]

    def close(self) -> None:
        return None


# ---------- helpers ----------
def _norm_cell(v: Any) -> Any:
    if isinstance(v, (Decimal, float)):
        return round(float(v), 4)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return v


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)


def _cells_equal(x: Any, y: Any, tol: float) -> bool:
    if _is_num(x) and _is_num(y):
        return abs(float(x) - float(y)) <= tol
    return _norm_cell(x) == _norm_cell(y)


def rows_match(a: list, b: list, tol: float = 0.1) -> bool:
    """Grader-style match: row order ignored, numeric cells may differ by +/- tol (default 0.1)."""
    if len(a) != len(b):
        return False
    remaining = [list(r) for r in b]
    for ra in a:
        for i, rb in enumerate(remaining):
            if len(ra) == len(rb) and all(
                _cells_equal(x, y, tol) for x, y in zip(ra, rb, strict=True)
            ):
                del remaining[i]
                break
        else:
            return False
    return True


def without_own_example(fn):
    """Wrap a retriever so a question's OWN verified reference SQL is not shown to the LLM.
    Otherwise the 10 sample questions would be 'answered' by copying their reference."""

    def wrapper(question: str) -> dict:
        ctx = fn(question)
        return {**ctx, "examples": [e for e in ctx["examples"] if e["question"] != question]}

    return wrapper


def load_questions(split: str | None, limit: int | None) -> list[dict]:
    qs = json.loads((DATA_DIR / "eval_questions.json").read_text(encoding="utf-8"))["questions"]
    if split:
        qs = [q for q in qs if q["split"] == split]
    return qs[:limit] if limit else qs


def load_examples() -> list[dict]:
    data = json.loads((DATA_DIR / "examples.json").read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data.get("examples", [])


def summarize(rows: list[dict]) -> dict:
    n = len(rows) or 1
    ok = [r for r in rows if r["success"]]
    matchable = [r for r in rows if r["result_matches_reference"] is not None]

    def group(key: str) -> dict:
        g: dict[str, list] = defaultdict(list)
        for r in rows:
            g[r[key]].append(r["success"])
        return {k: {"n": len(v), "success_rate": round(sum(v) / len(v), 3)} for k, v in g.items()}

    return {
        "questions": len(rows),
        "execution_success_rate": round(len(ok) / n, 3),
        "first_try_success_rate": round(sum(1 for r in ok if r["retries_used"] == 0) / n, 3),
        "recovered_by_correction": sum(1 for r in ok if r["retries_used"] > 0),
        "escalated_to_full_schema": sum(1 for r in rows if r["escalated"]),
        "avg_retries": round(sum(r["retries_used"] for r in rows) / n, 2),
        "avg_tokens": round(sum(r["prompt_tokens"] + r["output_tokens"] for r in rows) / n),
        "avg_latency_s": round(sum(r["latency_s"] for r in rows) / n, 2),
        "median_latency_s": round(statistics.median([r["latency_s"] for r in rows] or [0]), 2),
        "reference_match_rate": (
            round(sum(r["result_matches_reference"] for r in matchable) / len(matchable), 3)
            if matchable
            else None
        ),
        "reference_match_n": len(matchable),
        "by_split": group("split"),
        "by_difficulty": group("difficulty"),
    }


def to_markdown(summary: dict, rows: list[dict], dry: bool, own_excluded: bool = True) -> str:
    out = ["# SQL generation evaluation", ""]
    if dry:
        out += ["> DRY RUN: fake LLM/DB. Numbers only test the plumbing.", ""]
    if not own_excluded:
        out += [
            "> WARNING: each sample question's own reference SQL was in its prompt. "
            "Scores are inflated.",
            "",
        ]
    out += ["| Metric | Value |", "| --- | --- |"]
    for k in (
        "questions",
        "execution_success_rate",
        "first_try_success_rate",
        "recovered_by_correction",
        "escalated_to_full_schema",
        "avg_retries",
        "avg_tokens",
        "avg_latency_s",
        "reference_match_rate",
        "reference_match_n",
    ):
        out.append(f"| {k} | {summary[k]} |")
    out += ["", "## Failures", ""]
    fails = [r for r in rows if not r["success"]]
    if not fails:
        out.append("None.")
    for r in fails:
        out.append(
            f"- **{r['id']}** ({r['split']}, {r['difficulty']}): "
            f"stages={r['failed_stages']} - {(r['error'] or '')[:150]}"
        )
    return "\n".join(out) + "\n"


def _save(args: argparse.Namespace, rows: list[dict]) -> dict:
    """Write results.json/.md (called after every question so a crash loses nothing)."""
    summary = summarize(rows)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "dry_run": args.dry,
                "own_example_excluded": not args.keep_own_example,
                "summary": summary,
                "results": rows,
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    out.with_suffix(".md").write_text(
        to_markdown(summary, rows, args.dry, not args.keep_own_example), encoding="utf-8"
    )
    return summary


# ---------- main ----------
def run(args: argparse.Namespace) -> dict:
    questions = load_questions(args.split, args.limit)
    examples = load_examples()
    ref_sql = {e["question"]: e["sql"] for e in examples}

    if args.dry:
        llm, executor = ReplayLLM(examples), NullExecutor()
    else:
        from .executor import PostgresExecutor
        from .llm_client import GeminiClient

        llm, executor = GeminiClient(), PostgresExecutor()

    engine = TextToSQLEngine(llm, executor, dialect="postgres", max_retries=args.max_retries)
    if args.keep_own_example:
        retrieve_fn, full_schema_fn = retrieve, retrieve_full_schema
    else:
        retrieve_fn = without_own_example(retrieve)
        full_schema_fn = without_own_example(retrieve_full_schema)
    rows: list[dict] = []
    cached: dict[str, dict] = {}
    out_path = Path(args.out)
    if out_path.exists() and not args.resume:
        backup = out_path.with_name(out_path.stem + '.prev' + out_path.suffix)
        out_path.replace(backup)
        print(f'Existing {out_path.name} kept as {backup.name}')
    if args.resume and Path(args.out).exists():
        prev = json.loads(Path(args.out).read_text(encoding="utf-8"))
        cached = {
            r["id"]: r
            for r in prev.get("results", [])
            if r.get("success") and r.get("result_matches_reference") is not False
        }
        print(f"Resuming: keeping {len(cached)} successful result(s) from {args.out}")
    try:
        for i, q in enumerate(questions, 1):
            if q["id"] in cached:
                rows.append(cached[q["id"]])
                print(f"[{i}/{len(questions)}] {q['id']} cached (kept from previous run)")
                continue
            started = time.perf_counter()
            try:
                if args.baseline:
                    res = answer_baseline(q["question"], engine)
                else:
                    res = answer_question(
                        q["question"],
                        engine,
                        retrieve_fn=retrieve_fn,
                        full_schema_fn=full_schema_fn,
                        escalate_to_full_schema=not args.no_escalate,
                    )
            except Exception as exc:  # API quota / network / DB error: record and keep going
                msg = f"{type(exc).__name__}: {str(exc)[:300]}"
                res = SQLResult(question=q["question"], error=msg)
                res.attempts.append(Attempt(sql="", stage="runtime_error", error=msg))
                res.latency_s = time.perf_counter() - started
            matches = None
            if not args.dry and res.success and q["question"] in ref_sql:
                try:
                    _, ref_rows = executor.execute(ref_sql[q["question"]])
                    matches = rows_match(res.rows, ref_rows)
                except Exception:  # reference failed to run: leave as unknown
                    matches = None
            gold = set(q["gold_tables"])
            got = set(res.retrieval.get("tables", []))
            rows.append(
                {
                    "id": q["id"],
                    "split": q["split"],
                    "difficulty": q["difficulty"],
                    "question_type": q["question_type"],
                    "question": q["question"],
                    "success": res.success,
                    "sql": res.sql,
                    "error": res.error,
                    "retries_used": res.retries_used,
                    "failed_stages": [a.stage for a in res.attempts if a.error],
                    "llm_calls": res.llm_calls,
                    "prompt_tokens": res.prompt_tokens,
                    "output_tokens": res.output_tokens,
                    "latency_s": round(res.latency_s, 3),
                    "retrieval_mode": res.retrieval.get("mode"),
                    "retrieval_confidence": res.retrieval.get("confidence"),
                    "escalated": res.retrieval.get("escalated", False),
                    "tables_retrieved": sorted(got),
                    "gold_tables": sorted(gold),
                    "table_recall": round(len(gold & got) / len(gold), 3) if gold else None,
                    "result_matches_reference": matches,
                    "row_count": len(res.rows),
                }
            )
            print(
                f"[{i}/{len(questions)}] {q['id']} {'OK ' if res.success else 'FAIL'} "
                f"retries={res.retries_used} {res.latency_s:.1f}s"
            )
            _save(args, rows)
            pause = max(args.sleep, 60.0 / args.rpm if args.rpm else 0.0)
            if pause and i < len(questions):
                time.sleep(pause)
    finally:
        if rows:
            _save(args, rows)
        executor.close()

    summary = _save(args, rows)
    print("\n" + json.dumps(summary, indent=2))
    print(f"\nSaved {args.out} and {Path(args.out).with_suffix('.md')}")
    return summary


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--split", choices=["sample", "dev", "held_out"])
    p.add_argument("--limit", type=int)
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--max-retries", type=int, default=3)
    p.add_argument(
        "--rpm",
        type=float,
        default=0.0,
        help="requests/min cap for your API tier (free tier: 5). Pauses between questions",
    )
    p.add_argument(
        "--sleep", type=float, default=0.0, help="seconds between questions (rate limits)"
    )
    p.add_argument(
        "--keep-own-example",
        action="store_true",
        help="DON'T hide a question's own reference SQL from the prompt (inflates sample scores)",
    )
    p.add_argument(
        "--resume",
        action="store_true",
        help="keep successful questions already in --out, re-run only the failed/missing ones",
    )
    p.add_argument("--no-escalate", action="store_true", help="disable full-schema escalation")
    p.add_argument(
        "--baseline",
        action="store_true",
        help="schema + brief only, no retrieval (the baseline to measure first)",
    )
    p.add_argument("--dry", action="store_true", help="fake LLM + DB, no keys needed")
    args = p.parse_args(argv)
    load_dotenv()
    run(args)


if __name__ == "__main__":
    main()
