"""Column-aware, tolerance-aware result comparison; never uses SQL text as the primary metric."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any

@dataclass
class ResultComparison:
    equal: bool
    column_match: bool
    row_match: bool
    message: str
    expected_columns: list[str]
    actual_columns: list[str]
    def to_dict(self): return asdict(self)

def _cell_equal(a: Any, b: Any, absolute_tolerance: float, relative_tolerance: float) -> bool:
    if isinstance(a, (int, float, Decimal)) and not isinstance(a, bool) and isinstance(b, (int, float, Decimal)) and not isinstance(b, bool):
        return abs(float(a) - float(b)) <= max(absolute_tolerance, relative_tolerance * max(abs(float(a)), abs(float(b))))
    if isinstance(a, (date, datetime)) or isinstance(b, (date, datetime)):
        return str(a) == str(b)
    return a == b

def compare_results(expected_columns: list[str], expected_rows: list[list[Any]], actual_columns: list[str], actual_rows: list[list[Any]], *, ordering_policy: str = "unordered", column_policy: str = "strict", absolute_tolerance: float = 1e-6, relative_tolerance: float = 0.0) -> ResultComparison:
    norm = lambda values: [str(x).strip().lower() for x in values]
    exp_cols, act_cols = norm(expected_columns), norm(actual_columns)
    columns_ok = exp_cols == act_cols if column_policy == "strict" else set(exp_cols).issubset(set(act_cols))
    if not columns_ok:
        return ResultComparison(False, False, False, "output columns do not satisfy the explicit column policy", expected_columns, actual_columns)
    if len(expected_rows) != len(actual_rows):
        return ResultComparison(False, True, False, "row count differs", expected_columns, actual_columns)
    def row_equal(left, right): return len(left) == len(right) and all(_cell_equal(x, y, absolute_tolerance, relative_tolerance) for x, y in zip(left, right))
    if ordering_policy == "ordered": rows_ok = all(row_equal(x, y) for x, y in zip(expected_rows, actual_rows))
    else:
        remaining = list(actual_rows); rows_ok = True
        for row in expected_rows:
            for index, candidate in enumerate(remaining):
                if row_equal(row, candidate): remaining.pop(index); break
            else: rows_ok = False; break
    return ResultComparison(rows_ok, True, rows_ok, "matched" if rows_ok else "row values differ", expected_columns, actual_columns)
