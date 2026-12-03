"""Offline validation tests for generated data artifacts and documentation."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from models import ExampleSpec, RetrievalContext, RuleSpec, TableContext
from scripts.extract_schema import TARGET_TABLES, extract_schema

PACKAGE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PACKAGE_DIR / "data"
DOCS_PATH = PACKAGE_DIR / "docs" / "context_format.md"


def test_rules_have_required_fields_and_formulas() -> None:
    """Every rule in rules.json passes RuleSpec validation and covers all 5 formula templates."""
    payload = json.loads((DATA_DIR / "rules.json").read_text(encoding="utf-8"))
    rules = [RuleSpec.model_validate(item) for item in payload["rules"]]
    assert len(rules) >= 15

    ids = [r.id for r in rules]
    assert len(ids) == len(set(ids)), "Duplicate rule IDs found"

    formula_ids = {r.id for r in rules if r.formula_template}
    expected_formula_ids = {
        "rule_currency_units_and_rupee_to_crore",
        "rule_targets_daily_and_achievement",
        "rule_overdue_daily_stock_and_rate",
        "rule_attendance_credit_and_pct",
        "rule_rejection_rate_formula",
    }
    assert expected_formula_ids.issubset(formula_ids)


def test_schema_cards_match_csv_columns() -> None:
    """schema_cards.json matches all 7 tables and exact column names from schema_columns.csv."""
    cards_payload = json.loads((DATA_DIR / "schema_cards.json").read_text(encoding="utf-8"))
    assert set(cards_payload["tables"].keys()) == set(TARGET_TABLES)

    csv_cols: dict[str, list[str]] = {tbl: [] for tbl in TARGET_TABLES}
    with (PACKAGE_DIR / "inputs" / "schema_columns.csv").open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            csv_cols[row["table_name"]].append(row["column_name"])

    for tbl in TARGET_TABLES:
        card = TableContext.model_validate(cards_payload["tables"][tbl])
        assert [col.name for col in card.columns] == csv_cols[tbl]
        assert card.keywords


def test_schema_csv_fallback_extraction_works_offline(tmp_path: Path) -> None:
    """extract_schema(--from-csv) builds valid schema cards without a database."""
    out_file = tmp_path / "schema_cards.json"
    result = extract_schema(output_path=out_file, from_csv_only=True)
    assert out_file.exists()
    assert result["schema_source"] == "inputs/schema_columns.csv"
    assert set(result["tables"].keys()) == set(TARGET_TABLES)


def test_examples_are_valid_and_execution_verified() -> None:
    """All 10 sample queries pass ExampleSpec with execution_verified=True."""
    payload = json.loads((DATA_DIR / "examples.json").read_text(encoding="utf-8"))
    assert payload["answers_verified"] is False
    examples = [ExampleSpec.model_validate(item) for item in payload["examples"]]
    assert len(examples) == 10
    for ex in examples:
        assert ex.execution_verified is True
        assert ex.answers_verified is False
        assert ex.row_count is not None and ex.row_count >= 1
        assert ex.sql.strip().lower().startswith(("select", "with"))


def test_docs_example_and_schema_match_pydantic_model() -> None:
    """JSON example and JSON Schema in docs/context_format.md stay synced with RetrievalContext."""
    md_text = DOCS_PATH.read_text(encoding="utf-8")
    json_blocks = re.findall(r"```json\n(.*?)\n```", md_text, flags=re.DOTALL)
    assert len(json_blocks) == 2, (
        "Expected example JSON and JSON Schema blocks in context_format.md"
    )

    example_obj = json.loads(json_blocks[0])
    RetrievalContext.model_validate(example_obj)

    doc_schema = json.loads(json_blocks[1])
    assert doc_schema == RetrievalContext.model_json_schema()
