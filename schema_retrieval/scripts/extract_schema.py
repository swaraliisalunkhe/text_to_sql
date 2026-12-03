"""Extract PostgreSQL schema metadata and build data/schema_cards.json."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parent.parent
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

from db import execute_readonly_query, get_readonly_connection  # noqa: E402
from models import ColumnSpec, TableContext  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_CSV_PATH = PACKAGE_DIR / "inputs" / "schema_columns.csv"
DEFAULT_OUTPUT_PATH = PACKAGE_DIR / "data" / "schema_cards.json"

TARGET_TABLES: tuple[str, ...] = (
    "group_loans",
    "individual_loans",
    "outlet_targets",
    "outlets",
    "overdue_daily",
    "staff",
    "staff_attendance",
)

TABLE_CATALOG: dict[str, dict[str, Any]] = {
    "outlets": {
        "description": (
            "Master table of lending branches/outlets with geographic hierarchy "
            "(state, cluster, zone), tier, opening date, and group/individual portfolios "
            "in crores. Central join hub across loans, targets, overdue_daily, and staff."
        ),
        "key_columns": ["outlet_code"],
        "keywords": [
            "branch",
            "branches",
            "cluster",
            "cluster_name",
            "crore",
            "outlet",
            "outlets",
            "portfolio",
            "state",
            "tier",
            "zone",
            "zone_name",
        ],
        "columns": {
            "outlet_code": {
                "meaning": (
                    "Unique outlet/branch code used as the logical primary key across tables."
                ),
                "is_key": True,
                "gotchas": [
                    "No declared PK constraint in DB; joins logically to loans, "
                    "targets, overdue_daily, and staff."
                ],
            },
            "outlet_name": {"meaning": "Human-readable name of the outlet/branch."},
            "state_name": {"meaning": "Indian state where the outlet operates."},
            "cluster_name": {"meaning": "Operational cluster grouping multiple outlets."},
            "zone_name": {
                "meaning": "Geographic zone name (normal/title case, e.g. 'Deccan').",
                "gotchas": [
                    "Mixed/normal case in outlets and group_loans, whereas "
                    "individual_loans.zone is UPPER CASE."
                ],
            },
            "tier": {"meaning": "Outlet tier classification."},
            "opened_on": {"meaning": "Date the outlet opened."},
            "group_portfolio": {
                "meaning": "Group-loan portfolio size for the outlet.",
                "unit": "crore",
                "gotchas": ["Stored in crores (1 crore = 1e7 rupees), unlike rupee loan amounts."],
            },
            "indiv_portfolio": {
                "meaning": "Individual-loan portfolio size for the outlet.",
                "unit": "crore",
                "gotchas": ["Stored in crores (1 crore = 1e7 rupees), unlike rupee loan amounts."],
            },
        },
    },
    "staff": {
        "description": (
            "Employee master table with staff_no, full_name, position, reporting manager_id, "
            "assigned outlet_code, join/exit dates, and employment status (In Service/Separated)."
        ),
        "key_columns": ["staff_no", "outlet_code", "manager_id"],
        "keywords": [
            "ch",
            "cluster head",
            "employee",
            "employees",
            "exit_date",
            "go",
            "group officer",
            "in service",
            "individual officer",
            "io",
            "joined_on",
            "manager",
            "officer",
            "oh",
            "on roll",
            "outlet head",
            "position",
            "separated",
            "staff",
            "staff_status",
            "zh",
            "zonal head",
        ],
        "columns": {
            "staff_no": {
                "meaning": "Unique numeric employee ID used as logical primary key.",
                "is_key": True,
                "gotchas": [
                    "Joins to staff_attendance.staff_no, staff.manager_id, "
                    "and loans' officer_id / *_head_id."
                ],
            },
            "full_name": {"meaning": "Full name of the staff member."},
            "position": {
                "meaning": (
                    "Staff role label: GO, IO, OH, CH, ZH, plus "
                    "'Head - Lending Business' and 'Manager - Business MIS'."
                ),
                "gotchas": [
                    "Includes two non-acronym labels: "
                    "'Head - Lending Business' and 'Manager - Business MIS'."
                ],
            },
            "outlet_code": {
                "meaning": "Assigned outlet code joining to outlets.outlet_code.",
                "is_key": True,
                "gotchas": [
                    "27 staff intentionally have NULL outlet_code (intentional dirty data; "
                    "do not drop with INNER JOIN unless outlet-scoped)."
                ],
            },
            "manager_id": {
                "meaning": "Reporting manager's staff_no (self-join to staff.staff_no).",
                "is_key": True,
                "gotchas": ["1 staff member intentionally has NULL manager_id."],
            },
            "joined_on": {"meaning": "Date the staff member joined the organization."},
            "exit_date": {
                "meaning": "Date the staff member exited/separated, if applicable.",
                "gotchas": [
                    "Check alongside staff_status ('In Service' / 'Separated') "
                    "and joined_on for on-roll periods."
                ],
            },
            "staff_status": {
                "meaning": "Current employment status ('In Service' or 'Separated').",
            },
        },
    },
    "group_loans": {
        "description": (
            "Group-loan (JLG) applications and payouts (Apr-Jul 2026) with stage/stage_status "
            "tracking, event timestamps (created_ts, ready_at, paid_at, rejected_at), "
            "amounts in rupees, officer/head snapshots, and rejection metadata."
        ),
        "key_columns": ["loan_ref", "outlet_code", "officer_id"],
        "keywords": [
            "approved_amt",
            "bureau check",
            "created_ts",
            "credit review",
            "declined",
            "disbursal",
            "disbursement",
            "enrolment",
            "group",
            "group loan",
            "group loans",
            "group training",
            "group validation",
            "grt",
            "jlg",
            "paid",
            "paid_amt",
            "paid_at",
            "payout",
            "ready",
            "ready_at",
            "reject_reason",
            "rejected",
            "rejected_at",
            "rejected_by",
            "scheme",
            "settled",
            "stage",
            "stage_status",
            "top-up",
            "topup",
        ],
        "columns": {
            "loan_ref": {"meaning": "Unique group loan reference number.", "is_key": True},
            "outlet_code": {
                "meaning": "Outlet code joining to outlets.outlet_code.",
                "is_key": True,
            },
            "outlet_name": {"meaning": "Denormalized outlet name on the group loan."},
            "zone_name": {
                "meaning": "Zone name (normal/title case, e.g. 'Deccan').",
                "gotchas": ["Normal case; individual_loans.zone is UPPER CASE."],
            },
            "scheme": {
                "meaning": "Loan scheme formatted as 'CODE-Name'.",
                "gotchas": ["Schemes with 'GRT' code prefix are top-up group loans."],
            },
            "origin_type": {"meaning": "Origination source/channel of the group loan."},
            "requested_amt": {"meaning": "Requested loan amount.", "unit": "rupees"},
            "approved_amt": {"meaning": "Approved loan amount.", "unit": "rupees"},
            "stage": {
                "meaning": (
                    "Current pipeline stage: Enrolment > Bureau Check > Group Training > "
                    "Group Validation > Credit Review > Ready > Payout."
                ),
                "gotchas": [
                    "Do NOT filter only on stage for historical period event counts; "
                    "filter on event timestamps (created_ts, ready_at, paid_at, rejected_at)."
                ],
            },
            "stage_status": {
                "meaning": "Status in stage: Active, On Hold, Settled, Declined, or Exception.",
                "gotchas": [
                    "Paid-out group loans require stage='Payout' AND stage_status='Settled'."
                ],
            },
            "created_ts": {
                "meaning": "Timestamp when the group loan application was created (Apr-Jul 2026)."
            },
            "officer_id": {
                "meaning": "Loan officer staff_no joining to staff.staff_no.",
                "is_key": True,
            },
            "officer_name": {"meaning": "Denormalized loan officer name."},
            "ready_at": {
                "meaning": "Timestamp when the group loan became ready for payout.",
                "gotchas": [
                    "Use ready_at (NOT current stage='Ready') to count files "
                    "that became ready in a period."
                ],
            },
            "paid_at": {
                "meaning": "Timestamp when the group loan was paid out.",
                "gotchas": [
                    "Combine paid_at period filter with stage='Payout' AND "
                    "stage_status='Settled' for paid-out loans."
                ],
            },
            "paid_amt": {
                "meaning": "Paid-out/disbursed loan amount.",
                "unit": "rupees",
                "gotchas": ["Stored in rupees; divide by 1e7 (10000000.0) to convert to crores."],
            },
            "rejected_at": {"meaning": "Timestamp when the group loan was rejected."},
            "reject_reason": {"meaning": "Rejection reason description."},
            "rejected_by": {
                "meaning": "Actor identifier who rejected the group loan.",
                "gotchas": [
                    "Formatted as 'E-<staff_no>' text in group_loans "
                    "(unlike 'E<staff_no>' or 'SYSTEM' in individual_loans)."
                ],
            },
            "outlet_head_id": {
                "meaning": "Snapshot staff_no of the outlet head.",
                "is_key": True,
            },
            "cluster_head_id": {
                "meaning": "Snapshot staff_no of the cluster head.",
                "is_key": True,
            },
            "zonal_head_id": {"meaning": "Snapshot staff_no of the zonal head.", "is_key": True},
        },
    },
    "individual_loans": {
        "description": (
            "Individual-loan (IND) applications and payouts (Apr-Jul 2026) with stage/file_status "
            "tracking, event timestamps (applied_at, underwritten_at, ready_at, payout_at, "
            "rejected_at), amounts in rupees, product/segment codes, and officer/head snapshots."
        ),
        "key_columns": ["app_no", "outlet_id", "officer_id"],
        "keywords": [
            "app_no",
            "applied_at",
            "assessed_amt",
            "credit ok",
            "customer_segment",
            "disbursal",
            "disbursement",
            "done",
            "file_status",
            "grd",
            "graduated",
            "ind",
            "individual",
            "individual loan",
            "individual loans",
            "int",
            "lead",
            "loan_product",
            "new",
            "ntb",
            "ops check",
            "outlet_id",
            "payout",
            "payout_amt",
            "payout_at",
            "proposed_amt",
            "ready_at",
            "reject",
            "rejected_at",
            "rejected_by",
            "rejection",
            "repeat",
            "rjct",
            "rpt",
            "sanctioned_amt",
            "stage",
            "top-up",
            "topup",
            "underwriting",
            "wip",
            "zone",
        ],
        "columns": {
            "app_no": {"meaning": "Unique individual loan application number.", "is_key": True},
            "outlet_id": {
                "meaning": "Outlet code joining to outlets.outlet_code.",
                "is_key": True,
                "gotchas": [
                    "Column is named outlet_id (NOT outlet_code) and joins to outlets.outlet_code."
                ],
            },
            "zone": {
                "meaning": "Geographic zone name.",
                "gotchas": [
                    "Stored in UPPER CASE (e.g., 'DECCAN') and column is named zone "
                    "(not zone_name)."
                ],
            },
            "loan_product": {
                "meaning": "Individual loan product formatted as 'CODE-Name'.",
                "gotchas": ["Products with 'INT' code prefix are top-up individual loans."],
            },
            "customer_segment": {
                "meaning": (
                    "Customer segment code: NTB (new), RPT (repeat), GRD (graduated from group)."
                ),
            },
            "applied_at": {
                "meaning": "Timestamp when the application was submitted (Apr-Jul 2026)."
            },
            "stage": {
                "meaning": (
                    "Current pipeline stage: LEAD > UNDERWRITING > CREDIT OK > OPS CHECK > PAYOUT."
                ),
                "gotchas": [
                    "Use event timestamps (applied_at, ready_at, payout_at, rejected_at) "
                    "for period filtering, not current stage alone."
                ],
            },
            "file_status": {
                "meaning": "Application file status: WIP, DONE, or RJCT.",
                "gotchas": [
                    "Paid-out individual loans require stage='PAYOUT' AND file_status='DONE'."
                ],
            },
            "summary_status": {
                "meaning": "Legacy summary status column containing NULLs.",
                "gotchas": [
                    "IGNORE summary_status (contains NULLs); use stage and file_status instead."
                ],
            },
            "proposed_amt": {"meaning": "Proposed loan amount.", "unit": "rupees"},
            "assessed_amt": {"meaning": "Assessed loan amount.", "unit": "rupees"},
            "sanctioned_amt": {"meaning": "Sanctioned loan amount.", "unit": "rupees"},
            "payout_at": {
                "meaning": "Timestamp when the individual loan payout occurred.",
                "gotchas": [
                    "Combine payout_at period filter with stage='PAYOUT' AND file_status='DONE'."
                ],
            },
            "payout_amt": {
                "meaning": "Paid-out individual loan amount.",
                "unit": "rupees",
                "gotchas": ["Stored in rupees; divide by 1e7 (10000000.0) to convert to crores."],
            },
            "officer_id": {
                "meaning": "Individual loan officer staff_no joining to staff.staff_no.",
                "is_key": True,
            },
            "officer_name": {"meaning": "Denormalized loan officer name."},
            "underwriter_id": {"meaning": "Numeric ID of the underwriter."},
            "underwritten_at": {"meaning": "Timestamp when underwriting completed."},
            "ready_at": {"meaning": "Timestamp when the individual loan became ready for payout."},
            "rejected_by": {
                "meaning": "Actor who rejected the application.",
                "gotchas": [
                    "Formatted as 'E<staff_no>' (no hyphen) or 'SYSTEM', "
                    "unlike 'E-<staff_no>' in group_loans."
                ],
            },
            "reject_remarks": {"meaning": "Rejection remarks/notes."},
            "rejected_at": {"meaning": "Timestamp when the application was rejected."},
            "outlet_head_id": {
                "meaning": "Snapshot staff_no of the outlet head.",
                "is_key": True,
            },
            "cluster_head_id": {
                "meaning": "Snapshot staff_no of the cluster head.",
                "is_key": True,
            },
            "zonal_head_id": {"meaning": "Snapshot staff_no of the zonal head.", "is_key": True},
        },
    },
    "outlet_targets": {
        "description": (
            "Daily disbursement targets per outlet for group and individual loans (May-Jul 2026) "
            "stored in crores. Sum across days for monthly or MTD targets."
        ),
        "key_columns": ["outlet_code", "target_day"],
        "keywords": [
            "achievement",
            "daily target",
            "goal",
            "group_target",
            "indiv_target",
            "mtd",
            "outlet_targets",
            "target",
            "target_day",
            "targets",
        ],
        "columns": {
            "outlet_code": {
                "meaning": "Outlet code joining to outlets.outlet_code.",
                "is_key": True,
            },
            "target_day": {
                "meaning": "Calendar date for the daily target (May-Jul 2026).",
                "is_key": True,
                "gotchas": [
                    "Targets are daily rows; monthly target = SUM over month, MTD = SUM up to date."
                ],
            },
            "group_target": {
                "meaning": "Daily group-loan payout target for the outlet.",
                "unit": "crore",
                "gotchas": [
                    "Stored in crores; convert group_loans.paid_amt from rupees (/ 1e7) "
                    "before dividing by target."
                ],
            },
            "indiv_target": {
                "meaning": "Daily individual-loan payout target for the outlet.",
                "unit": "crore",
                "gotchas": [
                    "Stored in crores; convert individual_loans.payout_amt from rupees (/ 1e7) "
                    "before dividing by target."
                ],
            },
        },
    },
    "staff_attendance": {
        "description": (
            "Daily attendance log per staff member (May-Jul 2026; working days Mon-Sat, "
            "27 May 2026 holiday) with attendance_code values mapped to credit weights and "
            "scheduled-day rules."
        ),
        "key_columns": ["staff_no", "attendance_date"],
        "keywords": [
            "ab",
            "absent",
            "attendance",
            "attendance_code",
            "attendance_date",
            "cl",
            "credit",
            "ext",
            "hd",
            "hd/cl",
            "holiday",
            "leave",
            "lwp",
            "nj",
            "ph",
            "ph/pr",
            "pr",
            "present",
            "scheduled days",
            "sl",
            "staff_attendance",
            "wo",
            "wo/pr",
        ],
        "columns": {
            "staff_no": {"meaning": "Employee staff_no joining to staff.staff_no.", "is_key": True},
            "attendance_date": {
                "meaning": (
                    "Calendar date of attendance (May-Jul 2026; Mon-Sat working days, "
                    "27 May 2026 holiday)."
                ),
                "is_key": True,
            },
            "attendance_code": {
                "meaning": "Attendance status code.",
                "gotchas": [
                    "Credit: PR, WO/PR, PH/PR = 1.0; HD, HD/CL = 0.5; CL, SL, LWP, AB = 0.0.",
                    "Scheduled days denominator MUST EXCLUDE WO, PH, NJ, EXT.",
                ],
            },
        },
    },
    "overdue_daily": {
        "description": (
            "Daily STOCK snapshot of overdue loan accounts and DPD buckets per outlet and "
            "loan_type (JLG/IND) from May-Jul 2026. Never sum overdue_accounts across dates."
        ),
        "key_columns": ["outlet_code", "loan_type", "as_of_date"],
        "keywords": [
            "1_30",
            "31_60",
            "61_90",
            "90_plus",
            "as_of_date",
            "bucket",
            "cured",
            "dpd",
            "dues",
            "ind",
            "jlg",
            "loan_type",
            "new_overdue",
            "opening_current",
            "outlet_head",
            "overdue",
            "overdue rate",
            "overdue_accounts",
            "overdue_daily",
            "par",
            "stock",
        ],
        "columns": {
            "outlet_code": {
                "meaning": "Outlet code joining to outlets.outlet_code.",
                "is_key": True,
            },
            "loan_type": {
                "meaning": "Loan portfolio type: JLG (group loans) or IND (individual loans).",
                "is_key": True,
            },
            "as_of_date": {
                "meaning": "Snapshot date (May-Jul 2026).",
                "is_key": True,
                "gotchas": [
                    "Daily stock snapshot; always filter to ONE as_of_date "
                    "for stock or overdue rate."
                ],
            },
            "opening_current": {
                "meaning": (
                    "Opening count of current accounts on as_of_date "
                    "(denominator for overdue rate)."
                ),
                "gotchas": [
                    "Guard against zero denominator via NULLIF(opening_current, 0) "
                    "or opening_current > 0."
                ],
            },
            "dues_today": {"meaning": "Accounts with dues on as_of_date."},
            "dues_mtd": {"meaning": "Month-to-date accounts with dues as of as_of_date."},
            "new_overdue": {"meaning": "Accounts newly turning overdue on as_of_date."},
            "cured_today": {"meaning": "Overdue accounts cured on as_of_date."},
            "cured_mtd": {"meaning": "Month-to-date overdue accounts cured as of as_of_date."},
            "overdue_accounts": {
                "meaning": "Stock count of overdue accounts on as_of_date.",
                "gotchas": [
                    "Daily STOCK metric: NEVER sum overdue_accounts across multiple dates."
                ],
            },
            "opening_1_30": {"meaning": "Opening overdue accounts aged 1 to 30 days past due."},
            "opening_31_60": {"meaning": "Opening overdue accounts aged 31 to 60 days past due."},
            "opening_61_90": {"meaning": "Opening overdue accounts aged 61 to 90 days past due."},
            "opening_90_plus": {"meaning": "Opening overdue accounts aged over 90 days past due."},
            "outlet_head": {
                "meaning": "Outlet head text formatted as 'E-<staff_no> / NAME'.",
                "gotchas": ["Formatted text string, not a direct numeric staff_no foreign key."],
            },
        },
    },
}


def _fetch_columns_from_db(env_path: Path | None = None) -> list[dict[str, Any]]:
    """Query information_schema.columns for the 7 target tables."""
    sql = """
        SELECT table_name, ordinal_position, column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = ANY(%s)
        ORDER BY table_name, ordinal_position;
    """
    with get_readonly_connection(env_path=env_path) as conn:
        cols, rows = execute_readonly_query(conn, sql, (list(TARGET_TABLES),))
    return [dict(zip(cols, row, strict=True)) for row in rows]


def _load_columns_from_csv(csv_path: Path) -> list[dict[str, Any]]:
    """Fallback loader reading inputs/schema_columns.csv."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Fallback schema CSV not found at '{csv_path}'.")
    rows: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            if row["table_name"] in TARGET_TABLES:
                rows.append(
                    {
                        "table_name": row["table_name"],
                        "ordinal_position": int(row["ordinal_position"]),
                        "column_name": row["column_name"],
                        "data_type": row["data_type"],
                        "is_nullable": row["is_nullable"],
                        "column_default": row.get("column_default") or None,
                    }
                )
    rows.sort(key=lambda r: (r["table_name"], r["ordinal_position"]))
    return rows


def build_schema_cards(
    rows: list[dict[str, Any]],
    source: str,
) -> dict[str, Any]:
    """Assemble and validate schema_cards payload from raw column metadata."""
    grouped: dict[str, list[dict[str, Any]]] = {tbl: [] for tbl in TARGET_TABLES}
    for row in rows:
        tname = row["table_name"]
        if tname in grouped:
            grouped[tname].append(row)

    missing_tables = [tbl for tbl, cols in grouped.items() if not cols]
    if missing_tables:
        raise RuntimeError(f"Missing columns for table(s): {', '.join(missing_tables)}")

    tables_payload: dict[str, Any] = {}
    for table_name in sorted(TARGET_TABLES):
        meta = TABLE_CATALOG[table_name]
        col_meta_map: dict[str, dict[str, Any]] = meta["columns"]
        columns: list[dict[str, Any]] = []
        for row in sorted(grouped[table_name], key=lambda r: int(r["ordinal_position"])):
            cname = row["column_name"]
            c_meta = col_meta_map.get(cname, {})
            spec = ColumnSpec(
                name=cname,
                type=row["data_type"],
                nullable=str(row["is_nullable"]).upper() == "YES",
                meaning=c_meta.get("meaning", f"Column {cname} in {table_name}."),
                unit=c_meta.get("unit"),
                gotchas=sorted(c_meta.get("gotchas", [])),
                is_key=bool(c_meta.get("is_key", False)),
            )
            columns.append(spec.model_dump())

        card = TableContext(
            name=table_name,
            description=meta["description"],
            columns=[ColumnSpec(**c) for c in columns],
            key_columns=list(meta["key_columns"]),
            keywords=sorted(set(meta["keywords"])),
        )
        tables_payload[table_name] = card.model_dump()

    return {
        "schema_source": source,
        "table_count": len(tables_payload),
        "tables": tables_payload,
    }


def extract_schema(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    csv_path: Path = DEFAULT_CSV_PATH,
    env_path: Path | None = None,
    from_csv_only: bool = False,
) -> dict[str, Any]:
    """Extract schema metadata from PostgreSQL (or CSV fallback) and write schema_cards.json."""
    source = "information_schema"
    if from_csv_only:
        rows = _load_columns_from_csv(csv_path)
        source = "inputs/schema_columns.csv"
    else:
        try:
            rows = _fetch_columns_from_db(env_path=env_path)
            if not rows:
                raise RuntimeError("information_schema returned zero rows for target tables.")
        except Exception as exc:
            logger.warning(
                "Falling back to '%s' because information_schema query failed: %s",
                csv_path,
                exc,
            )
            rows = _load_columns_from_csv(csv_path)
            source = "inputs/schema_columns.csv"

    payload = build_schema_cards(rows=rows, source=source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    output_path.write_text(rendered, encoding="utf-8")
    logger.info(
        "Wrote %d table schema cards to '%s' (source=%s).",
        len(payload["tables"]),
        output_path,
        source,
    )
    return payload


def main() -> None:
    """CLI entry point for schema card extraction."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Extract schema cards to data/schema_cards.json.")
    parser.add_argument(
        "--from-csv",
        action="store_true",
        help="Use inputs/schema_columns.csv instead of DB.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Output JSON path.",
    )
    args = parser.parse_args()
    extract_schema(output_path=args.output, from_csv_only=args.from_csv)


if __name__ == "__main__":
    main()
