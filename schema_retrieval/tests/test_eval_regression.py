"""Regression tests verifying retrieval recall, precision, and eval harness integrity."""

from __future__ import annotations

import json
from pathlib import Path

from eval.run_eval import FAILURE_CATEGORIES, run_evaluation

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EVAL_PATH = PACKAGE_DIR / "data" / "eval_questions.json"


def test_eval_questions_cover_all_tables_and_splits() -> None:
    """eval_questions.json has >=70 questions across all 6 splits and covers all 7 tables."""
    payload = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    questions = payload["questions"]
    assert len(questions) >= 70

    splits = {q["split"] for q in questions}
    assert splits == {"sample", "dev", "tuned", "held_out", "held_out_2", "held_out_3"}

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


def test_split_recall_and_precision_regression(tmp_path: Path) -> None:
    """Regression guard: high recall is preserved across all splits with measured floors."""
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
    tuned_final = report["splits"]["tuned"]["final"]
    held_out_final = report["splits"]["held_out"]["final"]
    held_out_2_final = report["splits"]["held_out_2"]["final"]
    held_out_3_final = report["splits"]["held_out_3"]["final"]
    all_final = report["splits"]["all"]["final"]

    assert sample_final["table_recall"] >= 1.0
    assert sample_final["rule_recall"] >= 1.0
    assert sample_final["rule_precision"] >= 0.60

    assert dev_final["table_recall"] >= 1.0
    assert dev_final["rule_recall"] >= 1.0
    assert dev_final["rule_precision"] >= 0.50

    assert tuned_final["table_recall"] >= 1.0
    assert tuned_final["rule_recall"] >= 1.0
    assert tuned_final["rule_precision"] >= 0.70

    assert held_out_final["table_recall"] >= 1.0
    assert held_out_final["rule_recall"] >= 1.0
    assert held_out_final["rule_precision"] >= 0.52

    assert held_out_2_final["table_recall"] >= 1.0
    assert held_out_2_final["rule_recall"] >= 1.0
    assert held_out_2_final["rule_precision"] >= 0.64

    assert held_out_3_final["table_recall"] >= 0.95
    assert held_out_3_final["rule_recall"] >= 0.95
    assert held_out_3_final["rule_precision"] >= 0.55

    assert all_final["table_recall"] >= 0.99
    assert all_final["rule_recall"] >= 0.99
    assert all_final["rule_precision"] >= 0.55
    assert all_final["context_reduction_pct"] >= 65.0
    assert set(report["failure_breakdown"].keys()) == set(FAILURE_CATEGORIES)
