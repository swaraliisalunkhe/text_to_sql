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


def test_absence_synonyms_and_present_rate_retrieve_attendance() -> None:
    """Absence/leave/present-rate synonyms retrieve staff_attendance and attendance rule."""
    for question in (
        "Which cluster has the highest staff headcount and lowest absenteeism in July?",
        "What was the employee present rate across states in June 2026?",
        "Count unpaid leave days by outlet in May 2026.",
    ):
        result = retrieve(question)
        tables = {t["name"] for t in result["tables"]}
        rules = {r["id"] for r in result["rules"]}
        assert "staff_attendance" in tables
        assert "rule_attendance_credit_and_pct" in rules


@pytest.mark.parametrize(
    ("question", "expected_table", "expected_rules"),
    [
        (
            "Count loans by created_ts month.",
            "group_loans",
            {"rule_event_timestamps_over_stage", "rule_stage_workflows"},
        ),
        (
            "How many indivdual applications reached ready_at in June?",
            "individual_loans",
            {"rule_event_timestamps_over_stage", "rule_stage_workflows"},
        ),
        (
            "Total paid_amt by paid_at date in June.",
            "group_loans",
            {"rule_event_timestamps_over_stage", "rule_paid_out_definition"},
        ),
        (
            "List loans by rejected_at and stage_status in July.",
            "group_loans",
            {"rule_event_timestamps_over_stage", "rule_stage_workflows"},
        ),
        (
            "Show counts by file_status for applied_at in May.",
            "individual_loans",
            {"rule_event_timestamps_over_stage", "rule_stage_workflows"},
        ),
        (
            "Sum payout_amt by payout_at week in July.",
            "individual_loans",
            {"rule_event_timestamps_over_stage", "rule_paid_out_definition"},
        ),
    ],
)
def test_column_name_triggers_tables_and_rules(
    question: str,
    expected_table: str,
    expected_rules: set[str],
) -> None:
    """Timestamp and status column names trigger the matching table and required rules."""
    result = retrieve(question)
    tables = {t["name"] for t in result["tables"]}
    rules = {r["id"] for r in result["rules"]}
    assert expected_table in tables
    assert expected_rules.issubset(rules)


def test_low_weight_rule_cap_limits_contextual_rules() -> None:
    """Configurable max_low_weight_rules caps contextual rules without dropping core rules."""
    q = "Total individual-loan rejection rate for RPT NTB segments in Deccan zone by rejected_by?"
    uncapped = retrieve(q, config=SelectorConfig(max_low_weight_rules=10))
    capped_zero = retrieve(q, config=SelectorConfig(max_low_weight_rules=0))

    assert uncapped["debug"]["low_weight_rules_dropped"] == 0
    assert capped_zero["debug"]["low_weight_rules_dropped"] >= 1
    assert len(capped_zero["rules"]) < len(uncapped["rules"])
    assert "rule_rejection_rate_formula" in {r["id"] for r in capped_zero["rules"]}


def test_value_hint_noise_filtered_for_prose_and_hyphen_prefixes() -> None:
    """Prose words like payout/ready and hyphenated clusters do not emit noisy hints."""
    cluster_res = retrieve("Show daily dues in Coastal-2 cluster on 30 June.")
    cluster_hints = {
        (h["table"], h["column"], h["canonical_value"]) for h in cluster_res["value_hints"]
    }
    assert ("outlets", "cluster_name", "Coastal-2") in cluster_hints
    assert ("outlets", "zone_name", "Coastal") not in cluster_hints

    payout_res = retrieve("Total individual-loan payout in July 2026 in crore?")
    assert payout_res["value_hints"] == []

    ready_res = retrieve("How many group files became ready in July?")
    assert ready_res["value_hints"] == []


def test_staff_self_join_retains_join_rule() -> None:
    """Staff manager-hierarchy queries retain rule_joins_staff_and_snapshots."""
    res = retrieve("How many employees report directly to each CH manager?")
    assert {t["name"] for t in res["tables"]} == {"staff"}
    assert "rule_joins_staff_and_snapshots" in {r["id"] for r in res["rules"]}


@pytest.mark.parametrize(
    ("typo_question", "expected_table"),
    [
        ("Which clustr had the most opening_90_plus overdue accounts on 31 July?", "outlets"),
        ("Total indivdual loan payout in June 2026?", "individual_loans"),
        ("Which outlte had the highest target in July?", "outlets"),
        ("What was the attendence % across clusters in June?", "staff_attendance"),
        ("Show overdu rate by loan_type on 30 June 2026.", "overdue_daily"),
        ("Show attndence percentage across clusters in May.", "staff_attendance"),
        ("Count overdu accounts in Chattisgrh branches on 30 June.", "overdue_daily"),
    ],
)
def test_typo_tolerance_handles_1edit_2edit_and_entities(
    typo_question: str,
    expected_table: str,
) -> None:
    """Fuzzy matching recovers 1-edit (5+) and 2-edit (9+) typos across glossary and entities."""
    res = retrieve(typo_question)
    tables = {t["name"] for t in res["tables"]}
    assert expected_table in tables


def test_fuzzy_matching_guards_against_common_english_words() -> None:
    """Common English words near domain terms do not falsely match glossary or entity words."""
    res = retrieve("What is the trailing status execution quote to prevent normal reads?")
    assert res["debug"]["mode"] == "fallback_full_schema"
    assert res["debug"]["fallback_reason"] == "no_table_matched"
    assert all(score == 0.0 for score in res["scores"].values())


@pytest.mark.parametrize(
    "question",
    [
        "Which officer_id had the highest total payout_amt in July?",
        "Show payouts by officer_name in June.",
        "Which officer closed the most applications in May?",
        "Total payouts per IO in June.",
        "Total payouts per GO in June.",
        "Who oversaw the most disbursements in Deccan?",
        "Which head led the top zone in July?",
        "Count loans under each manager in May.",
        "Which zonal head led group payouts in July?",
        "Which cluster head had the top attendance in June?",
    ],
)
def test_officer_and_role_words_trigger_staff_and_join_rule(question: str) -> None:
    """All officer and leadership role phrases include staff and snapshot join guidance."""
    res = retrieve(question)
    tables = {t["name"] for t in res["tables"]}
    rules = {r["id"] for r in res["rules"]}
    assert "staff" in tables
    assert "rule_joins_staff_and_snapshots" in rules


@pytest.mark.parametrize(
    ("column_name", "expected_table"),
    [
        ("proposed_amt", "individual_loans"),
        ("assessed_amt", "individual_loans"),
        ("sanctioned_amt", "individual_loans"),
        ("opening_current", "overdue_daily"),
        ("dues_mtd", "overdue_daily"),
        ("cured_today", "overdue_daily"),
        ("attendance_code", "staff_attendance"),
        ("target_day", "outlet_targets"),
        ("exit_date", "staff"),
        ("group_portfolio", "outlets"),
    ],
)
def test_schema_column_names_trigger_owning_table(
    column_name: str,
    expected_table: str,
) -> None:
    """Any snake_case schema column mention reliably selects its owning table."""
    res = retrieve(f"Show breakdown by {column_name} in June.")
    tables = {t["name"] for t in res["tables"]}
    assert expected_table in tables


def test_loosened_rule_gates_include_stage_workflows_and_join_rules() -> None:
    """Related table + stage/status/date/officer concepts pull stage workflows and join rules."""
    rej = retrieve("Break down rejected group loans in July by reject_reason and rejected_at date.")
    rej_rules = {r["id"] for r in rej["rules"]}
    assert {"rule_stage_workflows", "rule_event_timestamps_over_stage"}.issubset(rej_rules)

    loan = retrieve("How many individual applications were approved in May?")
    loan_rules = {r["id"] for r in loan["rules"]}
    assert {
        "rule_stage_workflows",
        "rule_event_timestamps_over_stage",
        "rule_joins_outlet_id",
        "rule_joins_staff_and_snapshots",
    }.issubset(loan_rules)
