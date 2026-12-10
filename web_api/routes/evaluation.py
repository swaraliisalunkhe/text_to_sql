"""Evaluation artifact endpoints reading actual repository JSON reports."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ..config import PROJECT_ROOT

router = APIRouter()


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Evaluation artifact not found: {path.name}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _latest_history_dir() -> Path | None:
    history_root = PROJECT_ROOT / "evaluation" / "reports" / "history"
    if not history_root.is_dir():
        return None
    dirs = sorted((d for d in history_root.iterdir() if d.is_dir()), key=lambda p: p.name)
    return dirs[-1] if dirs else None


@router.get("/retrieval")
def get_retrieval_evaluation() -> dict:
    """Return actual schema_retrieval/eval/results.json and eval_questions.json."""
    results = _load_json(PROJECT_ROOT / "schema_retrieval" / "eval" / "results.json")
    questions_path = PROJECT_ROOT / "schema_retrieval" / "data" / "eval_questions.json"
    questions = _load_json(questions_path).get("questions", []) if questions_path.is_file() else []
    return {
        "source": "repository_artifact",
        "artifact_path": "schema_retrieval/eval/results.json",
        "results": results,
        "questions": questions,
    }


@router.get("/sql-generation")
def get_sql_generation_evaluation() -> dict:
    """Return historical Gemini/PostgreSQL SQL-generation evaluation runs."""
    eval_dir = PROJECT_ROOT / "sql_generation" / "eval"
    baseline = _load_json(eval_dir / "baseline_run.json")
    tuned_before = _load_json(eval_dir / "honest_run3_before.json")
    final_run = _load_json(eval_dir / "honest_run3.json")

    return {
        "source": "historical_evaluation",
        "disclaimer": (
            "Historical Gemini + PostgreSQL runs on 10 sample questions, not a fresh live execution. "
            "Execution success does not prove financial correctness; the comparator ignores row order "
            "and uses +/-0.1 numeric tolerance without verifying column labels."
        ),
        "runs": {
            "baseline": baseline,
            "tuned_before": tuned_before,
            "final": final_run,
        },
    }


@router.get("/testing")
def get_testing_evidence() -> dict:
    """Return Member 4 integrated evaluation and test-evidence metadata from the latest report."""
    latest_dir = _latest_history_dir()
    if latest_dir is None:
        return {
            "source": "repository_artifact",
            "available": False,
            "latest_run_id": None,
        }

    def _optional_json(name: str) -> dict | None:
        p = latest_dir / name
        if p.is_file():
            with p.open("r", encoding="utf-8") as f:
                return json.load(f)
        return None

    return {
        "source": "repository_artifact",
        "available": True,
        "latest_run_id": latest_dir.name,
        "combined_metrics": _optional_json("combined_metrics.json"),
        "member1_metrics": _optional_json("member1_metrics.json"),
        "member2_metrics": _optional_json("member2_metrics.json"),
        "member3_metrics": _optional_json("member3_metrics.json"),
        "environment_metadata": _optional_json("environment_metadata.json"),
        "run_manifest": _optional_json("run_manifest.json"),
    }
