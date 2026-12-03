"""Baseline schema retriever returning full schema context in the agreed contract."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

try:
    from .join_graph import list_join_hints, load_join_graph
    from .models import (
        ExampleSpec,
        RetrievalContext,
        RetrievalDebug,
        RuleSpec,
        TableContext,
    )
    from .value_lookup import find_value_hints_in_question, load_value_index
except ImportError:
    from join_graph import list_join_hints, load_join_graph
    from models import (
        ExampleSpec,
        RetrievalContext,
        RetrievalDebug,
        RuleSpec,
        TableContext,
    )
    from value_lookup import find_value_hints_in_question, load_value_index

logger = logging.getLogger(__name__)

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"


def _load_json_file(path: Path, description: str) -> dict[str, Any]:
    """Load a JSON artifact from disk with a clear error message if missing."""
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {description} file at '{path}'. "
            "Run the Day 1 data generation scripts before calling retrieve()."
        )
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _load_schema_tables(data_dir: Path) -> list[TableContext]:
    """Load and validate all table cards from schema_cards.json."""
    payload = _load_json_file(data_dir / "schema_cards.json", "schema cards")
    tables_dict = payload.get("tables", {})
    return [TableContext.model_validate(tables_dict[name]) for name in sorted(tables_dict)]


def _load_rules(data_dir: Path) -> list[RuleSpec]:
    """Load and validate all business rules from rules.json."""
    payload = _load_json_file(data_dir / "rules.json", "business rules")
    return [RuleSpec.model_validate(item) for item in payload.get("rules", [])]


def _load_examples(data_dir: Path) -> list[ExampleSpec]:
    """Load and validate all few-shot examples from examples.json."""
    payload = _load_json_file(data_dir / "examples.json", "few-shot examples")
    return [ExampleSpec.model_validate(item) for item in payload.get("examples", [])]


def retrieve(question: str, data_dir: Path | None = None) -> dict[str, Any]:
    """Return full schema cards, join hints, rules, value hints, and examples for a question.

    Day 1 baseline implementation: prioritizes 100% recall by returning all 7 tables,
    all join hints, all rules, and all examples, while still attaching deterministic
    case-aware value_hints matched from value_index.json.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string.")

    resolved_data_dir = data_dir or DATA_DIR
    cleaned_question = question.strip()

    tables = _load_schema_tables(resolved_data_dir)
    join_graph = load_join_graph(resolved_data_dir / "join_graph.json")
    join_hints = list_join_hints(graph=join_graph, primary_only=False)
    rules = _load_rules(resolved_data_dir)
    value_index = load_value_index(resolved_data_dir / "value_index.json")
    value_hints = find_value_hints_in_question(cleaned_question, index=value_index)
    examples = _load_examples(resolved_data_dir)

    context = RetrievalContext(
        question=cleaned_question,
        tables=tables,
        join_hints=join_hints,
        rules=rules,
        value_hints=value_hints,
        examples=examples,
        confidence=1.0,
        debug=RetrievalDebug(
            mode="baseline_full_schema",
            table_count=len(tables),
            rule_count=len(rules),
            example_count=len(examples),
            value_hint_count=len(value_hints),
            join_hint_count=len(join_hints),
        ),
    )
    logger.debug(
        "Retrieved baseline context for question (%d tables, %d rules, %d value_hints).",
        len(tables),
        len(rules),
        len(value_hints),
    )
    return context.model_dump()
