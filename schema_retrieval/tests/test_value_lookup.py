"""Offline unit tests for case-aware value lookup and PII exclusion."""

from __future__ import annotations

import pytest

from scripts.extract_values import FORBIDDEN_COLUMNS
from value_lookup import find_value_hints_in_question, load_value_index, lookup_value


@pytest.mark.parametrize("query_term", ["Deccan", "deccan", "DECCAN", "  Deccan  "])
def test_zone_lookup_handles_case_differences(query_term: str) -> None:
    """Zone 'Deccan' resolves across normal-case and UPPER-CASE columns."""
    hints = lookup_value(query_term)
    by_col = {(hint.table, hint.column): hint for hint in hints}

    assert ("outlets", "zone_name") in by_col
    assert by_col[("outlets", "zone_name")].canonical_value == "Deccan"

    assert ("group_loans", "zone_name") in by_col
    assert by_col[("group_loans", "zone_name")].canonical_value == "Deccan"

    assert ("individual_loans", "zone") in by_col
    assert by_col[("individual_loans", "zone")].canonical_value == "DECCAN"
    assert (
        "UPPER" in by_col[("individual_loans", "zone")].case_note
        or "upper" in by_col[("individual_loans", "zone")].case_note
    )


def test_question_value_hints_detect_deccan_and_io() -> None:
    """Question value extractor detects zone names and uppercase 2-letter position codes."""
    deccan_hints = find_value_hints_in_question(
        "Deccan's month-to-date group-loan achievement as of 15 July?"
    )
    assert {(h.table, h.column, h.canonical_value) for h in deccan_hints} == {
        ("group_loans", "zone_name", "Deccan"),
        ("individual_loans", "zone", "DECCAN"),
        ("outlets", "zone_name", "Deccan"),
    }

    io_hints = find_value_hints_in_question(
        "How many IO officers were on roll all of July but had fewer than 10 payouts?"
    )
    assert any(
        h.table == "staff" and h.column == "position" and h.canonical_value == "IO"
        for h in io_hints
    )

    no_go_false_positive = find_value_hints_in_question("How did loans go in July?")
    assert not any(h.canonical_value == "GO" for h in no_go_false_positive)


def test_value_index_excludes_pii_and_respects_cardinality_cap() -> None:
    """No person names or IDs are stored and every extracted column has <=200 distinct values."""
    index = load_value_index()
    max_card = index["max_cardinality"]
    assert max_card == 200

    for table_col, meta in index["columns"].items():
        assert meta["column"] not in FORBIDDEN_COLUMNS, f"Forbidden column leaked: {table_col}"
        if meta["extracted"]:
            assert meta["distinct_count"] <= max_card
            assert len(meta["values"]) == meta["distinct_count"]
