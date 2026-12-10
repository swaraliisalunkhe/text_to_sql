"""Database schema, relationships, and business rules endpoints."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ..config import PROJECT_ROOT

router = APIRouter()

DATA_DIR = PROJECT_ROOT / "schema_retrieval" / "data"
MEMBER1_DIR = PROJECT_ROOT / "Member1"


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Artifact not found: {path.name}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _load_row_counts() -> dict[str, int]:
    csv_path = MEMBER1_DIR / "table_row_counts.csv"
    counts: dict[str, int] = {}
    if not csv_path.is_file():
        return counts
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = (row.get("table_name") or "").strip()
            raw = (row.get("estimated_rows") or "").strip()
            if name and raw.isdigit():
                counts[name] = int(raw)
    return counts


@router.get("/schema")
def get_database_schema() -> dict:
    """Return documented schema cards and Member 1 row count estimates."""
    cards = _load_json(DATA_DIR / "schema_cards.json")
    row_counts = _load_row_counts()
    tables_dict = cards.get("tables", {})

    total_columns = 0
    total_estimated_rows = 0
    enriched_tables = {}
    for table_name, table_meta in tables_dict.items():
        cols = table_meta.get("columns", [])
        total_columns += len(cols)
        est_rows = row_counts.get(table_name)
        if est_rows is not None:
            total_estimated_rows += est_rows
        enriched_tables[table_name] = {
            **table_meta,
            "name": table_name,
            "estimated_rows": est_rows,
            "column_count": len(cols),
        }

    return {
        "database_name": "lending_sample",
        "schema_name": "public",
        "schema_source": cards.get("schema_source", "information_schema"),
        "table_count": len(enriched_tables),
        "column_count": total_columns,
        "total_estimated_rows": total_estimated_rows,
        "row_count_source": "Repository CSV estimate (Member1/table_row_counts.csv)",
        "has_declared_constraints": False,
        "data_quality_findings": [
            {
                "table": "staff",
                "column": "outlet_code",
                "null_count": 27,
                "status": "investigated_unchanged",
                "summary": (
                    "27 records in staff.outlet_code are NULL. Investigated by Member 1; "
                    "no reliable replacement values were found, so NULL values are preserved "
                    "unchanged rather than guessed (use LEFT JOIN when retaining all staff)."
                ),
            },
            {
                "table": "staff",
                "column": "manager_id",
                "null_count": 1,
                "status": "investigated_unchanged",
                "summary": (
                    "1 record in staff.manager_id is NULL. Investigated by Member 1; "
                    "no reliable replacement value was found, so the NULL value is preserved "
                    "unchanged rather than guessed."
                ),
            },
        ],
        "tables": enriched_tables,
    }


@router.get("/relationships")
def get_database_relationships() -> dict:
    """Return the 15 logical join relationships from join_graph.json."""
    graph = _load_json(DATA_DIR / "join_graph.json")
    edges = graph.get("edges", [])
    return {
        "relationship_count": len(edges),
        "declared_in_postgres": False,
        "source": "schema_retrieval/data/join_graph.json",
        "edges": edges,
    }


@router.get("/rules")
def get_business_rules() -> dict:
    """Return all documented business rules from rules.json."""
    rules_data = _load_json(DATA_DIR / "rules.json")
    rules = rules_data.get("rules", [])
    categories = sorted({r.get("category", "other") for r in rules})
    return {
        "rule_count": len(rules),
        "categories": categories,
        "source": "schema_retrieval/data/rules.json",
        "rules": rules,
    }
