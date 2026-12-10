"""Deterministic, privacy-preserving natural-language answer formatter.

Converts PostgreSQL SQLResult structures into readable natural-language answers
using only the returned columns, rows, and execution status. Never calls an LLM
and never sends database result rows to external services.
"""

from __future__ import annotations

import datetime as dt
import decimal
from typing import Any


def humanize_column(name: str) -> str:
    """Convert a snake_case SQL column name into a readable phrase."""
    cleaned = name.strip().replace("_", " ")
    return " ".join(cleaned.split()) or "value"


def format_value(value: Any) -> str:
    """Format a scalar database value for human readability without altering meaning."""
    if value is None:
        return "not recorded (NULL)"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, (float, decimal.Decimal)):
        num = float(value)
        if num.is_integer():
            return f"{int(num):,}"
        return f"{num:,.4f}".rstrip("0").rstrip(".")
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, dt.date):
        return value.strftime("%Y-%m-%d")
    return str(value)


def format_answer(result: dict[str, Any], max_rows: int = 1000) -> dict[str, Any]:
    """Generate a grounded, deterministic answer object from SQLResult.to_dict()."""
    success = bool(result.get("success"))
    columns: list[str] = list(result.get("columns") or [])
    rows: list[list[Any]] = list(result.get("rows") or [])
    row_count = len(rows)
    truncated = row_count >= max_rows

    if not success:
        error_msg = (result.get("error") or "The SQL query could not be completed.").strip()
        return {
            "text": None,
            "type": "error",
            "row_count": 0,
            "truncated": False,
            "error_summary": error_msg,
        }

    if row_count == 0:
        return {
            "text": (
                "The query executed successfully, but no matching records were found "
                "in the database for your question."
            ),
            "type": "empty",
            "row_count": 0,
            "truncated": False,
        }

    if row_count == 1 and len(columns) == 1:
        col_label = humanize_column(columns[0])
        val = rows[0][0] if rows[0] else None
        if val is None:
            text = f"The query completed, but {col_label} has no recorded value (NULL)."
        else:
            text = f"The answer to your question is {format_value(val)} ({col_label})."
        return {
            "text": text,
            "type": "single_value",
            "row_count": 1,
            "truncated": False,
        }

    if row_count == 1 and len(columns) > 1:
        row = rows[0]
        parts = [
            f"{humanize_column(col)} is {format_value(row[idx] if idx < len(row) else None)}"
            for idx, col in enumerate(columns)
        ]
        if len(parts) == 2:
            joined = f"{parts[0]} and {parts[1]}"
        else:
            joined = ", ".join(parts[:-1]) + f", and {parts[-1]}"
        return {
            "text": f"For your question, the database returned 1 record: {joined}.",
            "type": "single_row",
            "row_count": 1,
            "truncated": False,
        }

    col_labels = [humanize_column(c) for c in columns[:4]]
    col_summary = ", ".join(col_labels) + (", ..." if len(columns) > 4 else "")
    if truncated:
        text = (
            f"Returned {row_count:,} records (display capped at {max_rows:,} rows) "
            f"across {col_summary}. The returned records are shown in the table below."
        )
    else:
        text = (
            f"Found {row_count:,} matching records across {col_summary}. "
            "The detailed records are shown in the table below."
        )
    return {
        "text": text,
        "type": "table",
        "row_count": row_count,
        "truncated": truncated,
    }
