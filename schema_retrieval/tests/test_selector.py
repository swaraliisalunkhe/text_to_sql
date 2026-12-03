"""Offline unit tests for selector intents, join bridges, fallbacks, pruning, and LLM mock."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import llm_fallback
from retriever import retrieve
from selector import SelectorConfig

PACKAGE_DIR = Path(__file__).resolve().parent.parent


def test_intent_cross_loan_type_includes_both_tables_and_payout_rules() -> None:
    """Cross-loan-type queries always select both loan tables and payout/unit rules."""
    result = retrieve("Total payouts across both loan types by month?")
    tables = {t["name"] for t in result["tables"]}
    rule_ids = {r["id"] for r in result["rules"]}

    assert {"group_loans", "individual_loans"}.issubset(tables)
    assert "cross_loan_type" in result["debug"]["intent_flags"]
    assert "rule_paid_out_definition" in rule_ids
    assert "rule_currency_units_and_rupee_to_crore" in rule_ids


def test_intent_group_only_excludes_individual_loans() -> None:
    """Group-only questions do not unnecessarily pull in individual_loans."""
    result = retrieve("How many group loans were paid out in June 2026?")
    tables = {t["name"] for t in result["tables"]}
    assert tables == {"group_loans"}
    assert "group_only" in result["debug"]["intent_flags"]


def test_intent_individual_only_excludes_group_loans() -> None:
    """Individual-only questions select individual_loans and ignore summary_status."""
    result = retrieve("Total individual-loan payout in July 2026 in crore?")
    tables = {t["name"] for t in result["tables"]}
    assert tables == {"individual_loans"}
    assert "individual_only" in result["debug"]["intent_flags"]
    summary_col = next(c for c in result["tables"][0]["columns"] if c["name"] == "summary_status")
    assert any("IGNORE" in g for g in summary_col["gotchas"])


def test_intent_geo_aggregation_and_join_bridge_expansion() -> None:
    """Attendance by cluster selects staff_attendance + outlets and bridges via staff."""
    result = retrieve("Attendance % by cluster in June?")
    tables = {t["name"] for t in result["tables"]}
    assert tables == {"outlets", "staff", "staff_attendance"}
    assert "geo_aggregation" in result["debug"]["intent_flags"]
    assert result["debug"]["bridge_tables_added"] == ["staff"]

    join_conditions = {jh["on"] for jh in result["join_hints"]}
    assert "staff_attendance.staff_no = staff.staff_no" in join_conditions
    assert "staff.outlet_code = outlets.outlet_code" in join_conditions


def test_intent_target_achievement_and_overdue_and_periods() -> None:
    """Target/achievement, overdue, money unit, and period intents attach required rules."""
    ach = retrieve("Each zone's achievement against target in July?")
    assert {"group_loans", "individual_loans", "outlet_targets", "outlets"} == {
        t["name"] for t in ach["tables"]
    }
    assert "target_achievement" in ach["debug"]["intent_flags"]
    assert "money_unit" in ach["debug"]["intent_flags"]
    assert "period_filter" in ach["debug"]["intent_flags"]

    od = retrieve("Which outlets had overdue rate above 1.5% at end of July?")
    assert {"outlets", "overdue_daily"} == {t["name"] for t in od["tables"]}
    assert "overdue_intent" in od["debug"]["intent_flags"]
    assert "rule_overdue_daily_stock_and_rate" in {r["id"] for r in od["rules"]}


def test_value_linking_handles_deccan_case_differences() -> None:
    """Zone 'Deccan' resolves with exact table casing in value_hints."""
    indiv = retrieve("Total individual loan payouts in Deccan during July?")
    hints = {(h["table"], h["column"], h["canonical_value"]) for h in indiv["value_hints"]}
    assert ("individual_loans", "zone", "DECCAN") in hints

    grp = retrieve("Deccan's month-to-date group-loan achievement as of 15 July?")
    grp_hints = {(h["table"], h["column"], h["canonical_value"]) for h in grp["value_hints"]}
    assert ("group_loans", "zone_name", "Deccan") in grp_hints
    assert ("outlets", "zone_name", "Deccan") in grp_hints


def test_vague_question_triggers_full_schema_fallback() -> None:
    """Vague or out-of-vocabulary questions never return empty context and fall back to all 7."""
    result = retrieve("Give me a quick overview of everything happening lately.")
    assert len(result["tables"]) == 7
    assert result["debug"]["mode"] == "fallback_full_schema"
    assert result["debug"]["fallback_reason"] in {"no_table_matched", "low_confidence"}
    assert len(result["rules"]) >= 15


def test_column_prune_off_vs_on() -> None:
    """Column pruning is OFF by default and conservatively keeps key/time/status/amt when ON."""
    q = "How many group loans were paid out in June 2026?"
    full = retrieve(q, config=SelectorConfig(column_prune=False))
    pruned = retrieve(q, config=SelectorConfig(column_prune=True))

    full_cols = {c["name"] for c in full["tables"][0]["columns"]}
    pruned_cols = {c["name"] for c in pruned["tables"][0]["columns"]}
    assert len(full_cols) == 22
    assert len(pruned_cols) < len(full_cols)
    assert {"loan_ref", "outlet_code", "stage", "stage_status", "paid_at", "paid_amt"}.issubset(
        pruned_cols
    )
    assert pruned["debug"]["column_prune_enabled"] is True


def test_optional_llm_fallback_disabled_missing_key_and_mocked(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Optional Gemini fallback is off by default, skips cleanly if no key, and mocks API."""
    cards = json.loads((PACKAGE_DIR / "data" / "schema_cards.json").read_text(encoding="utf-8"))

    off_res = llm_fallback.suggest_tables_with_gemini("test", cards, enabled=False)
    assert off_res["skipped"] is True
    assert off_res["tables"] == []

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    empty_env = tmp_path / ".env"
    empty_env.write_text("", encoding="utf-8")
    no_key_res = llm_fallback.suggest_tables_with_gemini(
        "test", cards, enabled=True, env_path=empty_env
    )
    assert no_key_res["skipped"] is True
    assert "missing" in no_key_res["reason"].lower()

    captured: dict[str, Any] = {}

    def fake_call(prompt: str, api_key: str, model: str) -> str:
        captured["prompt"] = prompt
        return json.dumps({"tables": ["group_loans", "outlets", "not_a_real_table"]})

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    monkeypatch.setattr(llm_fallback, "_call_gemini_api", fake_call)
    mock_res = llm_fallback.suggest_tables_with_gemini("Deccan group loans?", cards, enabled=True)
    assert mock_res["skipped"] is False
    assert mock_res["tables"] == ["group_loans", "outlets"]
    assert "Available tables:" in captured["prompt"]
