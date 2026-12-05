"""Baseline run: raw schema + the project brief in the prompt, NO retrieval.

This is the number the team must measure first, so the retrieval module's gain is visible.
Uses schema_retrieval/inputs/schema_columns.csv (raw column list) and data/brief.txt.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from .engine import TextToSQLEngine
from .models import SQLResult

PKG_DIR = Path(__file__).resolve().parent
SCHEMA_CSV = PKG_DIR.parent / "schema_retrieval" / "inputs" / "schema_columns.csv"
BRIEF_TXT = PKG_DIR / "data" / "brief.txt"


def raw_schema_text(csv_path: Path = SCHEMA_CSV) -> str:
    """All tables/columns/types, nothing else."""
    cols: dict[str, list[tuple[int, str]]] = defaultdict(list)
    with csv_path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            col = f"{row['column_name']} {row['data_type']}"
            cols[row["table_name"]].append((int(row["ordinal_position"]), col))
    lines = []
    for table in sorted(cols):
        body = ", ".join(c for _, c in sorted(cols[table]))
        lines.append(f"Table {table}({body})")
    return "\n".join(lines)


def brief_text(path: Path = BRIEF_TXT) -> str:
    return "## Project brief\n" + path.read_text(encoding="utf-8").strip()


def answer_baseline(question: str, engine: TextToSQLEngine) -> SQLResult:
    """Schema + brief only. No rules, value hints, join hints or examples from Member 3."""
    result = engine.run(question, raw_schema_text(), brief_text())
    result.retrieval = {
        "mode": "baseline_schema_plus_brief",
        "confidence": None,
        "low_confidence": False,
        "tables": [],
        "escalated": False,
    }
    return result
