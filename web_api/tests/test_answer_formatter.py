"""Tests for the deterministic answer formatter and /api/query response contract."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient

from sql_generation.models import LLMResponse
from web_api.answer_formatter import format_answer
from web_api.main import app

client = TestClient(app)


def test_single_scalar_result():
    ans = format_answer(
        {
            "success": True,
            "columns": ["total_group_loans"],
            "rows": [[1245]],
        }
    )
    assert ans["type"] == "single_value"
    assert ans["row_count"] == 1
    assert ans["truncated"] is False
    assert "1,245" in ans["text"]
    assert "total group loans" in ans["text"]


def test_one_row_multiple_columns():
    ans = format_answer(
        {
            "success": True,
            "columns": ["zone_name", "total_payout_crore", "as_of_date"],
            "rows": [["Deccan", Decimal("14.5200"), dt.date(2026, 7, 15)]],
        }
    )
    assert ans["type"] == "single_row"
    assert ans["row_count"] == 1
    assert "Deccan" in ans["text"]
    assert "14.52" in ans["text"]
    assert "2026-07-15" in ans["text"]
    assert "zone name" in ans["text"]


def test_multiple_returned_rows():
    ans = format_answer(
        {
            "success": True,
            "columns": ["outlet_code", "payout_crore"],
            "rows": [["OUT01", 3.2], ["OUT02", 2.8], ["OUT03", 1.9]],
        }
    )
    assert ans["type"] == "table"
    assert ans["row_count"] == 3
    assert ans["truncated"] is False
    assert "3 matching records" in ans["text"]
    assert "outlet code" in ans["text"]


def test_empty_results():
    ans = format_answer({"success": True, "columns": ["outlet_code"], "rows": []})
    assert ans["type"] == "empty"
    assert ans["row_count"] == 0
    assert "no matching records" in ans["text"].lower()


def test_null_values_are_not_fabricated():
    scalar_null = format_answer(
        {"success": True, "columns": ["manager_id"], "rows": [[None]]}
    )
    assert scalar_null["type"] == "single_value"
    assert "NULL" in scalar_null["text"]

    row_null = format_answer(
        {
            "success": True,
            "columns": ["staff_no", "outlet_code"],
            "rows": [[101, None]],
        }
    )
    assert row_null["type"] == "single_row"
    assert "not recorded (NULL)" in row_null["text"]


def test_failed_sql_execution_produces_no_answer():
    ans = format_answer(
        {
            "success": False,
            "columns": [],
            "rows": [],
            "error": 'column "bad_col" does not exist',
        }
    )
    assert ans["type"] == "error"
    assert ans["text"] is None
    assert "bad_col" in ans["error_summary"]


def test_large_result_set_and_row_cap_messaging():
    rows = [[f"OUT{i:04d}", i] for i in range(1000)]
    ans = format_answer(
        {"success": True, "columns": ["outlet_code", "cnt"], "rows": rows},
        max_rows=1000,
    )
    assert ans["type"] == "table"
    assert ans["row_count"] == 1000
    assert ans["truncated"] is True
    assert "capped at 1,000" in ans["text"]


def test_query_endpoint_returns_answer_and_never_sends_rows_to_gemini():
    """Verify /api/query runs 1 LLM call for SQL generation only and never sends result rows to Gemini."""
    llm_calls: list[tuple[str, str]] = []

    class FakeGemini:
        def generate(self, system: str, prompt: str) -> LLMResponse:
            llm_calls.append((system, prompt))
            return LLMResponse(
                text="```sql\nSELECT COUNT(*) AS total_group_loans FROM group_loans\n```",
                prompt_tokens=150,
                output_tokens=20,
            )

    class FakeExecutor:
        def dry_run(self, sql: str) -> None:
            return None

        def execute(self, sql: str, max_rows: int = 1000):
            return ["total_group_loans"], [[1245]]

        def close(self) -> None:
            return None

    fake_status = {
        "api_available": True,
        "retrieval_available": True,
        "gemini_configured": True,
        "db_configured": True,
        "query_execution_available": True,
        "missing_config": [],
        "db_env_file_present": True,
    }

    with (
        patch("web_api.routes.query.get_config_status", return_value=fake_status),
        patch("web_api.routes.query.PostgresExecutor", return_value=FakeExecutor()),
        patch("web_api.routes.query.GeminiClient", return_value=FakeGemini()),
    ):
        resp = client.post(
            "/api/query",
            json={"question": "How many group loans were paid out in June 2026?"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "live_execution"
    assert body["answer"]["type"] == "single_value"
    assert "1,245" in body["answer"]["text"]
    # Exactly 1 Gemini call (for SQL generation), never a second call for answer summarization
    assert len(llm_calls) == 1
    assert "1245" not in llm_calls[0][1]
    # Original SQLResult fields and enriched Member 3 retrieval metadata preserved
    res = body["result"]
    assert res["success"] is True
    assert res["columns"] == ["total_group_loans"]
    assert res["rows"] == [[1245]]
    assert "group_loans" in res["retrieval"]["tables"]
    assert "group_loans" in res["retrieval"]["columns_by_table"]
    assert isinstance(res["retrieval"]["rules"], list)
    assert isinstance(res["retrieval"]["join_hints"], list)
