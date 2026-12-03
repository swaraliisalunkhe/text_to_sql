"""Regression tests verifying Day 2 retrieval recall and eval harness integrity."""

from __future__ import annotations

import json
from pathlib import Path

from eval.run_eval import FAILURE_CATEGORIES, run_evaluation

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EVAL_PATH = PACKAGE_DIR / "data" / "eval_questions.json"


def test_eval_questions_cover_all_tables_and_minimum_size() -> None:
    """eval_questions.json has >=40 questions, balanced splits, and covers all 7 tables."""
    payload = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    questions = payload["questions"]
    assert len(questions) >= 40

    splits = {q["split"] for q in questions}
    assert splits == {"sample", "dev", "held_out"}

    covered_tables = {tbl for q in questions for tbl in q["gold_tables"]}
    assert covered_tables == {
        "group_loans",
        "individual_loans",
        "outlet_targets",
        "outlets",
        "overdue_daily",
        "staff",
        "staff_attendance",
    }


def test_sample_split_table_and_rule_recall_regression(tmp_path: Path) -> None:
    """Regression guard: sample split recall must stay at 1.00 and dev recall >= 0.95."""
    out_json = tmp_path / "results.json"
    out_md = tmp_path / "results.md"
    report = run_evaluation(
        eval_path=EVAL_PATH,
        results_json_path=out_json,
        results_md_path=out_md,
    )
    assert out_json.exists() and out_md.exists()

    sample_final = report["splits"]["sample"]["final"]
    dev_final = report["splits"]["dev"]["final"]
    all_final = report["splits"]["all"]["final"]

    assert sample_final["table_recall"] >= 1.0
    assert sample_final["rule_recall"] >= 1.0
    assert dev_final["table_recall"] >= 0.95
    assert all_final["context_reduction_pct"] >= 50.0
    assert set(report["failure_breakdown"].keys()) == set(FAILURE_CATEGORIES)
