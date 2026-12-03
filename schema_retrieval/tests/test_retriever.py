"""Offline tests for the public retrieve(question) Day 2 API and contract."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from models import RetrievalContext
from retriever import retrieve
from selector import SelectorConfig

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES_PAYLOAD = json.loads((PACKAGE_DIR / "data" / "examples.json").read_text(encoding="utf-8"))
SAMPLE_QUESTIONS = [item["question"] for item in EXAMPLES_PAYLOAD["examples"]]
EVAL_PAYLOAD = json.loads(
    (PACKAGE_DIR / "data" / "eval_questions.json").read_text(encoding="utf-8")
)
EVAL_QUESTIONS = [item["question"] for item in EVAL_PAYLOAD["questions"]]


@pytest.mark.parametrize("question", SAMPLE_QUESTIONS)
def test_retrieve_matches_contract_for_all_sample_questions(question: str) -> None:
    """retrieve() returns a RetrievalContext-valid payload with top-k examples for samples."""
    result = retrieve(question)
    validated = RetrievalContext.model_validate(result)

    assert validated.question == question
    assert 1 <= len(validated.tables) <= 7
    assert len(validated.rules) >= 1
    assert 1 <= len(validated.examples) <= 3
    assert 0.0 <= validated.confidence <= 1.0
    assert validated.debug.mode in {"scored_retrieval", "fallback_full_schema"}
    assert validated.debug.table_count == len(validated.tables)
    assert validated.debug.rule_count == len(validated.rules)
    assert validated.debug.example_count == len(validated.examples)
    assert validated.debug.value_hint_count == len(validated.value_hints)
    assert validated.debug.join_hint_count == len(validated.join_hints)

    selected_names = {t.name for t in validated.tables}
    for hint in validated.join_hints:
        assert hint.from_table in selected_names
        assert hint.to_table in selected_names


@pytest.mark.parametrize("question", EVAL_QUESTIONS)
def test_retrieve_matches_contract_and_is_deterministic_on_all_eval_questions(
    question: str,
) -> None:
    """Every eval question validates against RetrievalContext and returns identical output."""
    first = retrieve(question)
    second = retrieve(question)
    RetrievalContext.model_validate(first)
    assert first == second


@pytest.mark.parametrize("bad_question", ["", "   "])
def test_retrieve_rejects_empty_question(bad_question: str) -> None:
    """Blank questions fail fast with ValueError."""
    with pytest.raises(ValueError, match="non-empty"):
        retrieve(bad_question)


def test_retrieve_baseline_mode_parity() -> None:
    """Baseline config returns all 7 tables and all 10 examples."""
    result = retrieve(
        "How many group loans were paid out in June 2026?",
        config=SelectorConfig(use_baseline=True),
    )
    validated = RetrievalContext.model_validate(result)
    assert validated.debug.mode == "baseline_full_schema"
    assert len(validated.tables) == 7
    assert len(validated.examples) == 10


def test_retrieve_from_package_root_import() -> None:
    """Package-level import `from schema_retrieval import retrieve` works cleanly."""
    import sys

    repo_root = str(PACKAGE_DIR.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from schema_retrieval import retrieve as pkg_retrieve

    result = pkg_retrieve("Total individual-loan payout in July 2026 in crore?")
    RetrievalContext.model_validate(result)
