from __future__ import annotations

import csv
import io
import re
import subprocess
import time
from collections import Counter
from pathlib import Path

from evaluation.contracts import AdapterAvailability, AdapterMetadata, CaseResult, EvaluationAdapter, EvaluationContext, EvaluationResult, StageMetrics

EXPECTED_TABLES = {"group_loans", "individual_loans", "outlets", "outlet_targets", "overdue_daily", "staff", "staff_attendance"}
SQL_TABLE = re.compile(r"\b(?:from|join)\s+([a-z_][\w.]*)", re.I)
MUTATING = re.compile(r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke)\b", re.I)


class Member1DatabaseAdapter(EvaluationAdapter):
    metadata = AdapterMetadata("member1_database", "member1", capabilities=("offline_schema", "live_read_only"))

    def _root(self, context: EvaluationContext) -> Path:
        return Path(context.repository_root) / "Member1"

    def _artifact(self, context: EvaluationContext, name: str) -> tuple[str | None, str]:
        local = self._root(context) / name
        if local.is_file():
            return local.read_text(encoding="utf-8-sig", errors="replace"), f"local:{local.relative_to(context.repository_root)}"
        # The handover is available on its remote ref in this repository. Reading it with
        # git-show is non-destructive and avoids pretending that it is part of main.
        spec = f"origin/database-validation:Member1/{name}"
        try:
            output = subprocess.check_output(["git", "show", spec], cwd=context.repository_root, text=True, stderr=subprocess.DEVNULL)
            return output, f"git-ref:{spec}"
        except Exception:
            return None, "unavailable"

    def availability(self, context: EvaluationContext) -> tuple[AdapterAvailability, str]:
        required = ["schema_columns.csv", "table_row_counts.csv", "Member1_Validation_Queries.sql"]
        missing = [name for name in required if self._artifact(context, name)[0] is None]
        return (AdapterAvailability.AVAILABLE, "") if not missing else (AdapterAvailability.NOT_AVAILABLE, "missing Member1 artifacts: " + ", ".join(missing))

    def evaluate(self, context: EvaluationContext) -> EvaluationResult:
        started = time.perf_counter(); availability, reason = self.availability(context)
        if availability != AdapterAvailability.AVAILABLE:
            return EvaluationResult(self.metadata, availability, "skipped", diagnostics=[reason])
        if context.mode == "live":
            return self._live_not_configured(context, started)
        schema_text, schema_source = self._artifact(context, "schema_columns.csv")
        counts_text, counts_source = self._artifact(context, "table_row_counts.csv")
        sql, sql_source = self._artifact(context, "Member1_Validation_Queries.sql")
        cases: list[CaseResult] = [CaseResult("m1.artifact_source", "observation", evidence={"schema": schema_source, "row_counts": counts_source, "validation_sql": sql_source})]
        rows = list(csv.DictReader(io.StringIO(schema_text or "")))
        headers = set(rows[0]) if rows else set()
        table_key = next((x for x in headers if x.lower() in {"table", "table_name", "tablename"}), None)
        column_key = next((x for x in headers if x.lower() in {"column", "column_name", "columnname"}), None)
        type_key = next((x for x in headers if "type" in x.lower()), None)
        nullable_key = next((x for x in headers if "null" in x.lower()), None)
        if not table_key or not column_key:
            cases.append(CaseResult("m1.metadata.required_fields", "fail", "CSV must name table and column fields", "error"))
            documented: set[str] = set(); duplicates = 0; invalid_types = 0
        else:
            documented = {str(r.get(table_key, "")).strip() for r in rows if r.get(table_key)}
            keys = [(str(r.get(table_key, "")).strip(), str(r.get(column_key, "")).strip()) for r in rows]
            duplicates = sum(v - 1 for v in Counter(keys).values() if v > 1)
            invalid_types = sum(not str(r.get(type_key, "")).strip() for r in rows) if type_key else len(rows)
            cases.extend([
                CaseResult("m1.tables.documented", "pass" if EXPECTED_TABLES <= documented else "warning", evidence={"missing": sorted(EXPECTED_TABLES-documented)}),
                CaseResult("m1.columns.nonempty", "pass" if all(c for _, c in keys) else "fail", severity="error"),
                CaseResult("m1.duplicate_columns", "pass" if not duplicates else "warning", evidence={"duplicates": duplicates}),
                CaseResult("m1.datatypes", "pass" if not invalid_types else "warning", evidence={"missing_types": invalid_types}),
                CaseResult("m1.nullability_metadata", "pass" if nullable_key else "warning", "nullable metadata field not identifiable"),
            ])
        estimated_counts = list(csv.DictReader(io.StringIO(counts_text or "")))
        query_tables = {x.split(".")[-1].lower() for x in SQL_TABLE.findall(sql)}
        unsafe = bool(MUTATING.search(sql))
        cases.append(CaseResult("m1.validation_queries.read_only", "fail" if unsafe else "pass", "mutating keyword found" if unsafe else "static scan only"))
        unknown = query_tables - documented
        cases.append(CaseResult("m1.validation_queries.documented_tables", "warning" if unknown else "pass", evidence={"unknown_tables": sorted(unknown)}))
        cards = Path(context.repository_root) / "schema_retrieval" / "data" / "schema_cards.json"
        cases.append(CaseResult("m1.member3_schema_consistency", "unverified" if not cards.is_file() else "observation", "schema-card comparison is conservative and naming differences need review"))
        metrics = [StageMetrics("database_offline", {"expected_table_coverage": len(documented & EXPECTED_TABLES)/len(EXPECTED_TABLES), "documented_tables": len(documented), "documented_columns": len(rows), "estimated_row_count_artifacts": len(estimated_counts), "duplicate_column_rate": duplicates/max(len(rows), 1), "validation_query_table_coverage": len(query_tables-documented)==0, "source": schema_source})]
        return EvaluationResult(self.metadata, availability, "completed", cases, metrics, duration_ms=(time.perf_counter()-started)*1000)

    def _live_not_configured(self, context: EvaluationContext, started: float) -> EvaluationResult:
        # Intentionally does not attempt a network connection until a project-specific safe connector is configured.
        return EvaluationResult(self.metadata, AdapterAvailability.SKIPPED, "skipped", diagnostics=["Live checks require an explicitly configured read-only PostgreSQL connector; no credentials are read or logged by this framework."], duration_ms=(time.perf_counter()-started)*1000)


