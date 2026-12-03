"""Extract low-cardinality categorical distinct values into data/value_index.json."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from psycopg2 import sql as psql

PACKAGE_DIR = Path(__file__).resolve().parent.parent
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

from db import execute_readonly_query, get_readonly_connection  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_PATH = PACKAGE_DIR / "data" / "value_index.json"
MAX_CARDINALITY = 200

CANDIDATE_COLUMNS: dict[str, tuple[str, ...]] = {
    "outlets": ("outlet_name", "state_name", "cluster_name", "zone_name", "tier"),
    "group_loans": ("zone_name", "stage", "stage_status", "scheme", "origin_type", "reject_reason"),
    "individual_loans": ("zone", "stage", "file_status", "loan_product", "customer_segment"),
    "staff": ("position", "staff_status"),
    "staff_attendance": ("attendance_code",),
    "overdue_daily": ("loan_type",),
}

FORBIDDEN_COLUMNS: frozenset[str] = frozenset(
    {
        "full_name",
        "officer_name",
        "officer_id",
        "staff_no",
        "manager_id",
        "underwriter_id",
        "outlet_head",
        "outlet_head_id",
        "cluster_head_id",
        "zonal_head_id",
        "rejected_by",
    }
)


def _classify_case_style(value: str) -> str:
    """Classify the casing pattern of a non-empty string value."""
    letters = [ch for ch in value if ch.isalpha()]
    if not letters:
        return "non_alpha"
    if all(ch.isupper() for ch in letters):
        return "upper"
    if all(ch.islower() for ch in letters):
        return "lower"
    if value == value.title():
        return "title"
    return "mixed"


def _build_case_note(table: str, column: str, canonical: str, all_styles: set[str]) -> str:
    """Describe case behavior for a value across matching columns."""
    style = _classify_case_style(canonical)
    if len(all_styles) > 1:
        return (
            f"{table}.{column} stores '{canonical}' ({style}); "
            "other columns use different casing for this value."
        )
    if style == "upper":
        return f"{table}.{column} stores values in UPPER CASE ('{canonical}')."
    return f"{table}.{column} stores '{canonical}' ({style})."


def extract_values(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    max_cardinality: int = MAX_CARDINALITY,
    env_path: Path | None = None,
) -> dict[str, Any]:
    """Query COUNT(DISTINCT) and extract DISTINCT values for columns with <= max_cardinality."""
    for table, cols in CANDIDATE_COLUMNS.items():
        for col in cols:
            if col in FORBIDDEN_COLUMNS:
                raise ValueError(f"Refusing to extract forbidden personal/ID column: {table}.{col}")

    column_records: dict[str, dict[str, Any]] = {}
    raw_value_occurrences: dict[str, list[dict[str, str]]] = {}

    with get_readonly_connection(env_path=env_path) as conn:
        for table in sorted(CANDIDATE_COLUMNS):
            for col in sorted(CANDIDATE_COLUMNS[table]):
                table_col = f"{table}.{col}"
                count_query = psql.SQL(
                    "SELECT COUNT(DISTINCT {col}) FROM {tbl} WHERE {col} IS NOT NULL;"
                ).format(col=psql.Identifier(col), tbl=psql.Identifier(table))
                _, count_rows = execute_readonly_query(conn, count_query.as_string(conn))
                distinct_count = int(count_rows[0][0])

                if distinct_count > max_cardinality:
                    logger.info(
                        "Skipping %s: distinct_count=%d exceeds limit=%d.",
                        table_col,
                        distinct_count,
                        max_cardinality,
                    )
                    column_records[table_col] = {
                        "table": table,
                        "column": col,
                        "distinct_count": distinct_count,
                        "extracted": False,
                        "reason": f"distinct_count ({distinct_count}) > {max_cardinality}",
                        "values": [],
                    }
                    continue

                distinct_query = psql.SQL(
                    "SELECT DISTINCT {col}::text AS val FROM {tbl} "
                    "WHERE {col} IS NOT NULL ORDER BY val;"
                ).format(col=psql.Identifier(col), tbl=psql.Identifier(table))
                _, rows = execute_readonly_query(conn, distinct_query.as_string(conn))
                values = sorted(str(row[0]) for row in rows if row[0] is not None)
                logger.info("Extracted %d distinct values for %s.", len(values), table_col)

                column_records[table_col] = {
                    "table": table,
                    "column": col,
                    "distinct_count": distinct_count,
                    "extracted": True,
                    "values": values,
                }

                for val in values:
                    norm_key = val.strip().lower()
                    if not norm_key:
                        continue
                    raw_value_occurrences.setdefault(norm_key, []).append(
                        {
                            "table": table,
                            "column": col,
                            "canonical_value": val,
                            "case_style": _classify_case_style(val),
                        }
                    )

    value_to_columns: dict[str, list[dict[str, str]]] = {}
    for norm_key in sorted(raw_value_occurrences):
        entries = raw_value_occurrences[norm_key]
        styles = {entry["case_style"] for entry in entries}
        annotated = [
            {
                "table": entry["table"],
                "column": entry["column"],
                "canonical_value": entry["canonical_value"],
                "case_style": entry["case_style"],
                "case_note": _build_case_note(
                    entry["table"],
                    entry["column"],
                    entry["canonical_value"],
                    styles,
                ),
            }
            for entry in sorted(
                entries,
                key=lambda item: (item["table"], item["column"], item["canonical_value"]),
            )
        ]
        value_to_columns[norm_key] = annotated

    payload = {
        "max_cardinality": max_cardinality,
        "columns": column_records,
        "value_to_columns": value_to_columns,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    output_path.write_text(rendered, encoding="utf-8")
    logger.info(
        "Wrote value index (%d columns checked, %d normalized values) to '%s'.",
        len(column_records),
        len(value_to_columns),
        output_path,
    )
    return payload


def main() -> None:
    """CLI entry point for value index extraction."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Extract low-cardinality value index.")
    parser.add_argument(
        "--max-cardinality",
        type=int,
        default=MAX_CARDINALITY,
        help="Maximum COUNT(DISTINCT) allowed to extract values.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Output JSON path.",
    )
    args = parser.parse_args()
    extract_values(output_path=args.output, max_cardinality=args.max_cardinality)


if __name__ == "__main__":
    main()
