import json
from pathlib import Path

from schema_retrieval import retrieve
from sql_generation.context import format_extras, format_schema
from sql_generation.validator import validate_sql

DATA = Path(__file__).resolve().parents[2] / "schema_retrieval" / "data"


def test_format_schema_and_extras_from_real_retriever():
    ctx = retrieve("How many group loans were paid out in June 2026?")
    schema, extras = format_schema(ctx), format_extras(ctx)
    assert "Table `group_loans`" in schema
    assert "(" in schema and "):" in schema  # column lines
    assert "## Business rules" in extras
    assert "## Reference examples" in extras


def test_value_hints_keep_exact_casing():
    ctx = retrieve("Deccan payout in July?")
    extras = format_extras(ctx)
    assert "Value hints" in extras and "'Deccan'" in extras


def test_validator_accepts_all_verified_examples():
    data = json.loads((DATA / "examples.json").read_text(encoding="utf-8"))
    examples = data if isinstance(data, list) else data["examples"]
    assert len(examples) == 10
    for e in examples:
        res = validate_sql(e["sql"], "postgres")
        assert res.ok, f"{e['id']}: {res.error}"


def test_validator_rejects_writes_and_multi_statements():
    assert not validate_sql("DELETE FROM staff", "postgres").ok
    assert not validate_sql("SELECT 1; DROP TABLE staff", "postgres").ok
    assert not validate_sql("", "postgres").ok
