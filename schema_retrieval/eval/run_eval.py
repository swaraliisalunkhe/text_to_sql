"""Offline evaluation harness, ablations, and failure analysis for schema_retrieval."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parent.parent
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

from retriever import retrieve  # noqa: E402
from selector import SelectorConfig  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_EVAL_PATH = PACKAGE_DIR / "data" / "eval_questions.json"
DEFAULT_RESULTS_JSON = PACKAGE_DIR / "eval" / "results.json"
DEFAULT_RESULTS_MD = PACKAGE_DIR / "eval" / "results.md"

SPLIT_ORDER: tuple[str, ...] = ("sample", "dev", "tuned", "held_out", "held_out_2", "held_out_3")

SPLIT_DISPLAY_LABELS: dict[str, str] = {
    "sample": "sample",
    "dev": "dev",
    "tuned": "tuned",
    "held_out": "held_out",
    "held_out_2": "held_out_2 (mostly unseen)",
    "held_out_3": "held_out_3 (unseen)",
    "all_previous_60": "all_previous_60",
    "all": "all",
}

FAILURE_CATEGORIES: tuple[str, ...] = (
    "missing synonym",
    "ambiguous term",
    "value not linked",
    "join bridge missing",
    "wrong intent flag",
    "other",
)

# Recorded Day 2 ("before") snapshot across the original 46 questions before Day 3 refinements.
DAY2_BEFORE_SNAPSHOT: dict[str, dict[str, Any]] = {
    "sample": {
        "count": 10,
        "table_recall": 1.0,
        "table_precision": 1.0,
        "exact_set_match": 1.0,
        "rule_recall": 1.0,
        "rule_precision": 0.6162,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.2,
        "avg_approx_tokens": 3823.9,
    },
    "dev": {
        "count": 18,
        "table_recall": 1.0,
        "table_precision": 0.9206,
        "exact_set_match": 0.8333,
        "rule_recall": 1.0,
        "rule_precision": 0.5398,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.4167,
        "avg_approx_tokens": 3508.0,
    },
    "tuned": {
        "count": 2,
        "table_recall": 0.8333,
        "table_precision": 0.75,
        "exact_set_match": 0.0,
        "rule_recall": 0.625,
        "rule_precision": 0.6667,
        "value_hint_hit_rate": None,
        "value_hint_precision": None,
        "avg_approx_tokens": 3384.8,
    },
    "held_out": {
        "count": 16,
        "table_recall": 1.0,
        "table_precision": 0.9323,
        "exact_set_match": 0.8125,
        "rule_recall": 1.0,
        "rule_precision": 0.628,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.4697,
        "avg_approx_tokens": 3983.2,
    },
    "all_original_46": {
        "count": 46,
        "table_recall": 0.9928,
        "table_precision": 0.9345,
        "exact_set_match": 0.8261,
        "rule_recall": 0.9837,
        "rule_precision": 0.5926,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.3974,
        "avg_approx_tokens": 3736.6,
    },
}

# Recorded pre-Round-4 ("before") snapshot across the 60 existing questions.
BEFORE_ROUND4_SNAPSHOT: dict[str, dict[str, Any]] = {
    "sample": {
        "count": 10,
        "table_recall": 1.0,
        "table_precision": 1.0,
        "exact_set_match": 1.0,
        "rule_recall": 1.0,
        "rule_precision": 0.9833,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.75,
        "avg_approx_tokens": 3618.85,
    },
    "dev": {
        "count": 18,
        "table_recall": 1.0,
        "table_precision": 0.9206,
        "exact_set_match": 0.8333,
        "rule_recall": 1.0,
        "rule_precision": 0.8713,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.625,
        "avg_approx_tokens": 3381.57,
    },
    "tuned": {
        "count": 2,
        "table_recall": 1.0,
        "table_precision": 0.75,
        "exact_set_match": 0.5,
        "rule_recall": 1.0,
        "rule_precision": 1.0,
        "value_hint_hit_rate": None,
        "value_hint_precision": None,
        "avg_approx_tokens": 3715.38,
    },
    "held_out": {
        "count": 16,
        "table_recall": 1.0,
        "table_precision": 0.9635,
        "exact_set_match": 0.875,
        "rule_recall": 1.0,
        "rule_precision": 0.9323,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.7222,
        "avg_approx_tokens": 3622.75,
    },
    "held_out_2": {
        "count": 14,
        "table_recall": 0.9286,
        "table_precision": 1.0,
        "exact_set_match": 0.8571,
        "rule_recall": 0.9048,
        "rule_precision": 0.9619,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.7222,
        "avg_approx_tokens": 3100.5,
    },
    "all_previous_60": {
        "count": 60,
        "table_recall": 0.9833,
        "table_precision": 0.9581,
        "exact_set_match": 0.8667,
        "rule_recall": 0.9778,
        "rule_precision": 0.9317,
        "value_hint_hit_rate": 1.0,
        "value_hint_precision": 0.6894,
        "avg_approx_tokens": 3430.97,
    },
}

ABLATIONS: tuple[tuple[str, SelectorConfig], ...] = (
    ("baseline_all", SelectorConfig(use_baseline=True)),
    (
        "keyword_only",
        SelectorConfig(
            use_value_linking=False,
            use_join_expansion=False,
            use_rule_selection=False,
            use_intent_flags=False,
            use_confidence_fallback=False,
        ),
    ),
    (
        "keyword_plus_value",
        SelectorConfig(
            use_join_expansion=False,
            use_rule_selection=False,
            use_intent_flags=False,
            use_confidence_fallback=False,
        ),
    ),
    (
        "keyword_value_plus_join",
        SelectorConfig(
            use_rule_selection=False,
            use_intent_flags=False,
            use_confidence_fallback=False,
        ),
    ),
    (
        "keyword_value_join_plus_rules_intent",
        SelectorConfig(use_confidence_fallback=False),
    ),
    ("full_day3_column_prune_off", SelectorConfig(column_prune=False)),
    ("full_day3_column_prune_on", SelectorConfig(column_prune=True)),
)


def _approx_tokens(payload: dict[str, Any]) -> float:
    """Estimate token count deterministically as serialized characters / 4."""
    serialized = json.dumps(payload, sort_keys=True)
    return len(serialized) / 4.0


def _classify_failure(
    item: dict[str, Any],
    result: dict[str, Any],
    missed_tables: list[str],
    missed_rules: list[str],
) -> str:
    """Classify why a question missed a gold table or rule."""
    debug = result.get("debug", {})
    pred_tables = {t["name"] for t in result.get("tables", [])}
    expected_entities = item.get("expected_value_entities", [])

    if expected_entities:
        actual_pairs = {(vh["table"], vh["column"]) for vh in result.get("value_hints", [])}
        if any((e["table"], e["column"]) not in actual_pairs for e in expected_entities):
            return "value not linked"

    if missed_tables:
        if item.get("question_type") == "cross_loan_type" and "cross_loan_type" not in debug.get(
            "intent_flags", []
        ):
            return "wrong intent flag"
        if set(missed_tables) & {"staff", "outlets"} and len(pred_tables) >= 1:
            return "join bridge missing"
        if item.get("question_type") == "vague_or_ambiguous":
            return "ambiguous term"
        return "missing synonym"

    if missed_rules:
        if item.get("question_type") == "cross_loan_type":
            return "wrong intent flag"
        if item.get("question_type") == "vague_or_ambiguous":
            return "ambiguous term"
        return "other"

    return "other"


def _evaluate_single(
    item: dict[str, Any],
    config: SelectorConfig,
    data_dir: Path,
) -> dict[str, Any]:
    """Run retrieve() on one eval question and compute per-question metrics."""
    result = retrieve(item["question"], data_dir=data_dir, config=config)
    pred_tables = {t["name"] for t in result["tables"]}
    gold_tables = set(item["gold_tables"])

    table_recall = len(pred_tables & gold_tables) / len(gold_tables) if gold_tables else 1.0
    table_precision = len(pred_tables & gold_tables) / len(pred_tables) if pred_tables else 0.0
    exact_match = float(pred_tables == gold_tables)

    pred_rules = {r["id"] for r in result["rules"]}
    gold_rules = set(item["gold_rules"])
    rule_recall = len(pred_rules & gold_rules) / len(gold_rules) if gold_rules else 1.0
    rule_precision = (
        len(pred_rules & gold_rules) / len(pred_rules)
        if pred_rules
        else (1.0 if not gold_rules else 0.0)
    )

    expected_entities = item.get("expected_value_entities", [])
    expected_pairs = {
        (ent["table"], ent["column"], ent["canonical_value"]) for ent in expected_entities
    }
    found_pairs = {
        (vh["table"], vh["column"], vh["canonical_value"]) for vh in result["value_hints"]
    }

    value_hit: float | None = None
    if expected_pairs:
        value_hit = len(expected_pairs & found_pairs) / len(expected_pairs)

    value_precision: float | None = None
    if found_pairs:
        value_precision = len(expected_pairs & found_pairs) / len(found_pairs)
    elif expected_pairs:
        value_precision = 0.0

    missed_tables = sorted(gold_tables - pred_tables)
    missed_rules = sorted(gold_rules - pred_rules)

    failure_cause = (
        _classify_failure(item, result, missed_tables, missed_rules)
        if (missed_tables or missed_rules)
        else None
    )

    return {
        "id": item["id"],
        "split": item["split"],
        "is_sample": item["is_sample"],
        "difficulty": item["difficulty"],
        "question_type": item["question_type"],
        "question": item["question"],
        "gold_tables": sorted(gold_tables),
        "pred_tables": sorted(pred_tables),
        "missed_tables": missed_tables,
        "gold_rules": sorted(gold_rules),
        "pred_rules": sorted(pred_rules),
        "missed_rules": missed_rules,
        "extra_rules": sorted(pred_rules - gold_rules),
        "table_recall": round(table_recall, 4),
        "table_precision": round(table_precision, 4),
        "exact_set_match": exact_match,
        "rule_recall": round(rule_recall, 4),
        "rule_precision": round(rule_precision, 4),
        "value_hint_hit": value_hit,
        "value_hint_precision": value_precision,
        "tables_returned": len(pred_tables),
        "rules_returned": len(pred_rules),
        "value_hints_returned": len(found_pairs),
        "approx_tokens": round(_approx_tokens(result), 2),
        "mode": result["debug"]["mode"],
        "confidence": result["confidence"],
        "failure_cause": failure_cause,
    }


def _aggregate_metrics(
    records: list[dict[str, Any]],
    baseline_avg_tokens: float,
) -> dict[str, Any]:
    """Aggregate evaluation metrics across a subset of question records."""
    n = len(records)
    if n == 0:
        return {"count": 0}
    value_hits = [r["value_hint_hit"] for r in records if r["value_hint_hit"] is not None]
    value_precs = [
        r["value_hint_precision"] for r in records if r["value_hint_precision"] is not None
    ]
    avg_tokens = sum(r["approx_tokens"] for r in records) / n
    reduction_pct = (
        (1.0 - (avg_tokens / baseline_avg_tokens)) * 100.0 if baseline_avg_tokens > 0 else 0.0
    )
    return {
        "count": n,
        "table_recall": round(sum(r["table_recall"] for r in records) / n, 4),
        "zero_miss_table_rate": round(sum(1 for r in records if r["table_recall"] == 1.0) / n, 4),
        "table_precision": round(sum(r["table_precision"] for r in records) / n, 4),
        "exact_set_match": round(sum(r["exact_set_match"] for r in records) / n, 4),
        "rule_recall": round(sum(r["rule_recall"] for r in records) / n, 4),
        "rule_precision": round(sum(r["rule_precision"] for r in records) / n, 4),
        "value_hint_hit_rate": (
            round(sum(value_hits) / len(value_hits), 4) if value_hits else None
        ),
        "value_hint_precision": (
            round(sum(value_precs) / len(value_precs), 4) if value_precs else None
        ),
        "avg_tables_returned": round(sum(r["tables_returned"] for r in records) / n, 4),
        "avg_rules_returned": round(sum(r["rules_returned"] for r in records) / n, 4),
        "avg_approx_tokens": round(avg_tokens, 2),
        "context_reduction_pct": round(reduction_pct, 2),
    }


def run_evaluation(
    eval_path: Path = DEFAULT_EVAL_PATH,
    results_json_path: Path = DEFAULT_RESULTS_JSON,
    results_md_path: Path = DEFAULT_RESULTS_MD,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Run baseline, full Day 3 retriever, and ablations across all splits and emit reports."""
    resolved_data_dir = data_dir or (PACKAGE_DIR / "data")
    eval_payload = json.loads(eval_path.read_text(encoding="utf-8"))
    questions: list[dict[str, Any]] = eval_payload["questions"]

    ablation_records: dict[str, list[dict[str, Any]]] = {}
    for name, cfg in ABLATIONS:
        ablation_records[name] = [
            _evaluate_single(q, config=cfg, data_dir=resolved_data_dir) for q in questions
        ]

    baseline_records = ablation_records["baseline_all"]
    baseline_avg_tokens_all = sum(r["approx_tokens"] for r in baseline_records) / len(
        baseline_records
    )
    baseline_tokens_by_split: dict[str, float] = {}
    for split_name in SPLIT_ORDER:
        split_recs = [r for r in baseline_records if r["split"] == split_name]
        baseline_tokens_by_split[split_name] = (
            sum(r["approx_tokens"] for r in split_recs) / len(split_recs)
            if split_recs
            else baseline_avg_tokens_all
        )

    final_records = ablation_records["full_day3_column_prune_off"]

    split_summary: dict[str, Any] = {
        split_name: {
            "baseline": _aggregate_metrics(
                [r for r in baseline_records if r["split"] == split_name],
                baseline_tokens_by_split[split_name],
            ),
            "final": _aggregate_metrics(
                [r for r in final_records if r["split"] == split_name],
                baseline_tokens_by_split[split_name],
            ),
        }
        for split_name in SPLIT_ORDER
    }

    orig_46_ids = {f"q_{i:02d}" for i in range(1, 47)}
    base_46 = [r for r in baseline_records if r["id"] in orig_46_ids]
    final_46 = [r for r in final_records if r["id"] in orig_46_ids]
    base_tok_46 = sum(r["approx_tokens"] for r in base_46) / len(base_46)
    split_summary["all_original_46"] = {
        "baseline": _aggregate_metrics(base_46, base_tok_46),
        "final": _aggregate_metrics(final_46, base_tok_46),
    }

    prev_60_ids = {f"q_{i:02d}" for i in range(1, 61)}
    base_60 = [r for r in baseline_records if r["id"] in prev_60_ids]
    final_60 = [r for r in final_records if r["id"] in prev_60_ids]
    base_tok_60 = sum(r["approx_tokens"] for r in base_60) / len(base_60)
    split_summary["all_previous_60"] = {
        "baseline": _aggregate_metrics(base_60, base_tok_60),
        "final": _aggregate_metrics(final_60, base_tok_60),
    }

    split_summary["all"] = {
        "baseline": _aggregate_metrics(baseline_records, baseline_avg_tokens_all),
        "final": _aggregate_metrics(final_records, baseline_avg_tokens_all),
    }

    question_types = sorted({q["question_type"] for q in questions})
    by_type_summary: dict[str, Any] = {}
    for qtype in question_types:
        base_sub = [r for r in baseline_records if r["question_type"] == qtype]
        final_sub = [r for r in final_records if r["question_type"] == qtype]
        base_tok = sum(r["approx_tokens"] for r in base_sub) / len(base_sub)
        by_type_summary[qtype] = _aggregate_metrics(final_sub, base_tok)

    ablation_summary: dict[str, Any] = {}
    for name, _ in ABLATIONS:
        recs = ablation_records[name]
        ablation_summary[name] = {
            "all": _aggregate_metrics(recs, baseline_avg_tokens_all),
            "held_out": _aggregate_metrics(
                [r for r in recs if r["split"] == "held_out"],
                baseline_tokens_by_split["held_out"],
            ),
            "held_out_2": _aggregate_metrics(
                [r for r in recs if r["split"] == "held_out_2"],
                baseline_tokens_by_split["held_out_2"],
            ),
            "held_out_3": _aggregate_metrics(
                [r for r in recs if r["split"] == "held_out_3"],
                baseline_tokens_by_split["held_out_3"],
            ),
            "sample_plus_dev": _aggregate_metrics(
                [r for r in recs if r["split"] in {"sample", "dev", "tuned"}],
                sum(
                    r["approx_tokens"]
                    for r in baseline_records
                    if r["split"] in {"sample", "dev", "tuned"}
                )
                / sum(1 for r in baseline_records if r["split"] in {"sample", "dev", "tuned"}),
            ),
        }

    failures = [
        {
            "id": r["id"],
            "split": r["split"],
            "question_type": r["question_type"],
            "question": r["question"],
            "cause": r["failure_cause"],
            "missed_tables": r["missed_tables"],
            "missed_rules": r["missed_rules"],
        }
        for r in final_records
        if r["missed_tables"] or r["missed_rules"]
    ]
    cause_counts = Counter(f["cause"] for f in failures)
    failure_breakdown = {cat: cause_counts.get(cat, 0) for cat in FAILURE_CATEGORIES}

    report = {
        "token_approximation_note": (
            "Approximate token counts are computed deterministically as len(json) / 4."
        ),
        "optimism_caveat": (
            "Evaluation questions are self-written from domain rules; "
            "results are optimistic compared to the 19 unseen hidden grading questions."
        ),
        "question_counts": {
            "total": len(questions),
            **{sp: sum(1 for q in questions if q["split"] == sp) for sp in SPLIT_ORDER},
        },
        "before_day2": DAY2_BEFORE_SNAPSHOT,
        "before_round4": BEFORE_ROUND4_SNAPSHOT,
        "splits": split_summary,
        "by_question_type": by_type_summary,
        "ablations": ablation_summary,
        "failure_breakdown": failure_breakdown,
        "failures": failures,
        "per_question_final": final_records,
    }

    results_json_path.parent.mkdir(parents=True, exist_ok=True)
    results_json_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    results_md_path.write_text(_render_markdown(report), encoding="utf-8")
    logger.info(
        "Wrote evaluation results to '%s' and '%s' (%d questions).",
        results_json_path,
        results_md_path,
        len(questions),
    )
    return report


def _fmt_pct(val: float | None) -> str:
    """Format a 0..1 ratio cleanly as percentage."""
    if val is None:
        return "N/A"
    return f"{val * 100:.1f}%"


def _render_markdown(report: dict[str, Any]) -> str:
    """Render deterministic Markdown evaluation report."""
    counts = report["question_counts"]
    lines = [
        "# Schema Retrieval Evaluation Results",
        "",
        f"> **Caveat**: {report['optimism_caveat']}",
        f"> **Token note**: {report['token_approximation_note']}",
        "",
        (
            f"Evaluated **{counts['total']}** questions: "
            f"`sample` ({counts['sample']}), `dev` ({counts['dev']}), "
            f"`tuned` ({counts['tuned']}), `held_out` ({counts['held_out']}), "
            f"`held_out_2 (mostly unseen)` ({counts['held_out_2']}), "
            f"`held_out_3 (unseen)` ({counts['held_out_3']})."
        ),
        "",
        "## Before (Pre-Recall Pass) vs After (Fuzzy Typos, Staff/Col Triggers & Recall Gates)",
        "",
        "| Split | Stage | Count | Table Recall | Table Prec | Exact Set | "
        "Rule Recall | Rule Prec | Value Hit | Value Prec | Approx Tokens (`chars/4`) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for sp in ("sample", "dev", "tuned", "held_out", "held_out_2", "all_previous_60"):
        b = report["before_round4"][sp]
        a = report["splits"][sp]["final"]
        label = SPLIT_DISPLAY_LABELS.get(sp, sp)
        lines.append(
            f"| `{label}` | `before` | {b['count']} | {_fmt_pct(b['table_recall'])} | "
            f"{_fmt_pct(b['table_precision'])} | {_fmt_pct(b['exact_set_match'])} | "
            f"{_fmt_pct(b['rule_recall'])} | {_fmt_pct(b['rule_precision'])} | "
            f"{_fmt_pct(b['value_hint_hit_rate'])} | {_fmt_pct(b['value_hint_precision'])} | "
            f"{b['avg_approx_tokens']:.0f} |"
        )
        lines.append(
            f"| `{label}` | `after` | {a['count']} | {_fmt_pct(a['table_recall'])} | "
            f"{_fmt_pct(a['table_precision'])} | {_fmt_pct(a['exact_set_match'])} | "
            f"{_fmt_pct(a['rule_recall'])} | {_fmt_pct(a['rule_precision'])} | "
            f"{_fmt_pct(a['value_hint_hit_rate'])} | {_fmt_pct(a['value_hint_precision'])} | "
            f"{a['avg_approx_tokens']:.0f} |"
        )

    h3_base = report["splits"]["held_out_3"]["baseline"]
    h3_final = report["splits"]["held_out_3"]["final"]
    lines.extend(
        [
            "",
            "## Separate Evaluation on New `held_out_3` (Unseen, Not Tuned)",
            "",
            "| Config | Count | Table Recall | Table Prec | Exact Set | Rule Recall | "
            "Rule Prec | Value Hit | Value Prec | Avg Tables | Approx Tokens (`chars/4`) | "
            "Reduction |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            f"| `baseline` | {h3_base['count']} | {_fmt_pct(h3_base['table_recall'])} | "
            f"{_fmt_pct(h3_base['table_precision'])} | {_fmt_pct(h3_base['exact_set_match'])} | "
            f"{_fmt_pct(h3_base['rule_recall'])} | {_fmt_pct(h3_base['rule_precision'])} | "
            f"{_fmt_pct(h3_base['value_hint_hit_rate'])} | "
            f"{_fmt_pct(h3_base['value_hint_precision'])} | "
            f"{h3_base['avg_tables_returned']:.2f} | "
            f"{h3_base['avg_approx_tokens']:.0f} | "
            f"{h3_base['context_reduction_pct']:.1f}% |",
            f"| `final` | {h3_final['count']} | {_fmt_pct(h3_final['table_recall'])} | "
            f"{_fmt_pct(h3_final['table_precision'])} | "
            f"{_fmt_pct(h3_final['exact_set_match'])} | "
            f"{_fmt_pct(h3_final['rule_recall'])} | {_fmt_pct(h3_final['rule_precision'])} | "
            f"{_fmt_pct(h3_final['value_hint_hit_rate'])} | "
            f"{_fmt_pct(h3_final['value_hint_precision'])} | "
            f"{h3_final['avg_tables_returned']:.2f} | "
            f"{h3_final['avg_approx_tokens']:.0f} | "
            f"{h3_final['context_reduction_pct']:.1f}% |",
        ]
    )

    lines.extend(
        [
            "",
            "## Split Summary: Baseline vs Final (`column_prune=False`)",
            "",
            "| Split | Config | Count | Table Recall | Table Prec | Exact Set | "
            "Rule Recall | Rule Prec | Value Hit | Value Prec | Avg Tables | "
            "Approx Tokens (`chars/4`) | Reduction |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | "
            "---: | ---: | ---: | ---: |",
        ]
    )
    for split_name in (*SPLIT_ORDER, "all"):
        label = SPLIT_DISPLAY_LABELS.get(split_name, split_name)
        for mode_name in ("baseline", "final"):
            m = report["splits"][split_name][mode_name]
            lines.append(
                f"| `{label}` | `{mode_name}` | {m['count']} | "
                f"{_fmt_pct(m['table_recall'])} | {_fmt_pct(m['table_precision'])} | "
                f"{_fmt_pct(m['exact_set_match'])} | {_fmt_pct(m['rule_recall'])} | "
                f"{_fmt_pct(m['rule_precision'])} | {_fmt_pct(m['value_hint_hit_rate'])} | "
                f"{_fmt_pct(m['value_hint_precision'])} | {m['avg_tables_returned']:.2f} | "
                f"{m['avg_approx_tokens']:.0f} | {m['context_reduction_pct']:.1f}% |"
            )

    lines.extend(
        [
            "",
            "## Metrics by Question Type (Final)",
            "",
            "| Question Type | Count | Table Recall | Table Prec | Exact Set | "
            "Rule Recall | Rule Prec | Avg Tables | Approx Tokens (`chars/4`) | Reduction |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for qtype, m in sorted(report["by_question_type"].items()):
        lines.append(
            f"| `{qtype}` | {m['count']} | {_fmt_pct(m['table_recall'])} | "
            f"{_fmt_pct(m['table_precision'])} | {_fmt_pct(m['exact_set_match'])} | "
            f"{_fmt_pct(m['rule_recall'])} | {_fmt_pct(m['rule_precision'])} | "
            f"{m['avg_tables_returned']:.2f} | {m['avg_approx_tokens']:.0f} | "
            f"{m['context_reduction_pct']:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## Ablations (All, Held-Out, Held-Out 2, and Held-Out 3)",
            "",
            "| Ablation | All Table Recall | All Table Prec | All Rule Recall | All Rule Prec | "
            "Held-Out Recall | Held-Out 2 Recall | Held-Out 3 Recall | Avg Tables | "
            "Approx Tokens (`chars/4`) | Reduction |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for name, _ in ABLATIONS:
        a = report["ablations"][name]["all"]
        h1 = report["ablations"][name]["held_out"]
        h2 = report["ablations"][name]["held_out_2"]
        h3 = report["ablations"][name]["held_out_3"]
        lines.append(
            f"| `{name}` | {_fmt_pct(a['table_recall'])} | {_fmt_pct(a['table_precision'])} | "
            f"{_fmt_pct(a['rule_recall'])} | {_fmt_pct(a['rule_precision'])} | "
            f"{_fmt_pct(h1['table_recall'])} | {_fmt_pct(h2['table_recall'])} | "
            f"{_fmt_pct(h3['table_recall'])} | "
            f"{a['avg_tables_returned']:.2f} | {a['avg_approx_tokens']:.0f} | "
            f"{a['context_reduction_pct']:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## Failure Breakdown by Cause (Final)",
            "",
            "| Cause Category | Count |",
            "| --- | ---: |",
        ]
    )
    for cat in FAILURE_CATEGORIES:
        lines.append(f"| {cat} | {report['failure_breakdown'][cat]} |")

    if report["failures"]:
        lines.extend(
            [
                "",
                "### Individual Missed Questions",
                "",
                "| ID | Split | Cause | Missed Tables | Missed Rules | Question |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for fail in report["failures"]:
            mt = ", ".join(fail["missed_tables"]) or "-"
            mr = ", ".join(fail["missed_rules"]) or "-"
            lines.append(
                f"| `{fail['id']}` | `{fail['split']}` | {fail['cause']} | "
                f"{mt} | {mr} | {fail['question']} |"
            )
    else:
        lines.extend(["", "No missed tables or rules in Final across the evaluation set."])

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    """CLI entry point for schema retrieval evaluation."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Evaluate schema retrieval and run ablations.")
    parser.add_argument("--eval-file", type=Path, default=DEFAULT_EVAL_PATH)
    parser.add_argument("--results-json", type=Path, default=DEFAULT_RESULTS_JSON)
    parser.add_argument("--results-md", type=Path, default=DEFAULT_RESULTS_MD)
    args = parser.parse_args()
    run_evaluation(
        eval_path=args.eval_file,
        results_json_path=args.results_json,
        results_md_path=args.results_md,
    )


if __name__ == "__main__":
    main()
