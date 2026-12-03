"""Offline unit tests for join_graph path finding."""

from __future__ import annotations

import pytest

from join_graph import find_join_path, find_join_paths_for_tables, list_join_hints


def test_join_path_staff_attendance_to_outlets() -> None:
    """staff_attendance reaches outlets in two hops through staff."""
    path = find_join_path("staff_attendance", "outlets")
    assert len(path) == 2
    join_conditions = [edge.on for edge in path]
    assert "staff_attendance.staff_no = staff.staff_no" in join_conditions
    assert "staff.outlet_code = outlets.outlet_code" in join_conditions


def test_join_path_individual_loans_uses_outlet_id() -> None:
    """individual_loans connects to outlets via outlet_id = outlet_code."""
    path = find_join_path("individual_loans", "outlets")
    assert len(path) == 1
    assert path[0].on == "individual_loans.outlet_id = outlets.outlet_code"


def test_join_path_same_table_is_empty() -> None:
    """Joining a table to itself returns an empty join path."""
    assert find_join_path("outlets", "outlets") == []


def test_join_path_unknown_table_raises() -> None:
    """Unknown table names raise a clear ValueError."""
    with pytest.raises(ValueError, match="Unknown table"):
        find_join_path("nonexistent_table", "outlets")


def test_find_join_paths_for_multiple_tables() -> None:
    """Connecting three tables returns deduplicated join hints."""
    hints = find_join_paths_for_tables(["staff_attendance", "outlets", "overdue_daily"])
    conditions = {hint.on for hint in hints}
    assert "staff_attendance.staff_no = staff.staff_no" in conditions
    assert "staff.outlet_code = outlets.outlet_code" in conditions
    assert "overdue_daily.outlet_code = outlets.outlet_code" in conditions


def test_list_join_hints_non_empty() -> None:
    """All edges in join_graph.json load cleanly."""
    hints = list_join_hints()
    assert len(hints) >= 10
