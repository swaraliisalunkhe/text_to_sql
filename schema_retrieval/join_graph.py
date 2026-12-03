"""Join graph loader and shortest-path finder between database tables."""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from typing import Any

try:
    from .models import JoinHint
except ImportError:
    from models import JoinHint

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_JOIN_GRAPH_PATH = PACKAGE_DIR / "data" / "join_graph.json"


def load_join_graph(path: Path | None = None) -> dict[str, Any]:
    """Load the join graph JSON file from disk."""
    target = path or DEFAULT_JOIN_GRAPH_PATH
    if not target.exists():
        raise FileNotFoundError(f"Join graph file not found at '{target}'.")
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def list_join_hints(
    graph: dict[str, Any] | None = None,
    primary_only: bool = False,
) -> list[JoinHint]:
    """Return join hints from the join graph in deterministic order."""
    data = graph if graph is not None else load_join_graph()
    edges = data.get("edges", [])
    hints: list[JoinHint] = []
    for edge in edges:
        if primary_only and not edge.get("is_primary", True):
            continue
        hints.append(
            JoinHint(
                from_table=edge["from_table"],
                to_table=edge["to_table"],
                on=edge["on"],
                relationship=edge["relationship"],
                notes=edge.get("notes", ""),
            )
        )
    return hints


def find_join_path(
    source_table: str,
    target_table: str,
    graph: dict[str, Any] | None = None,
    primary_only: bool = True,
) -> list[JoinHint]:
    """Find the shortest join path between two tables using deterministic BFS."""
    data = graph if graph is not None else load_join_graph()
    known_tables = set(data.get("tables", []))
    for tbl in (source_table, target_table):
        if known_tables and tbl not in known_tables:
            raise ValueError(f"Unknown table '{tbl}'. Known tables: {sorted(known_tables)}")

    if source_table == target_table:
        return []

    adjacency: dict[str, list[tuple[str, JoinHint]]] = {}
    edges = sorted(
        data.get("edges", []),
        key=lambda e: (
            0 if e.get("is_primary", True) else 1,
            e["from_table"],
            e["to_table"],
            e["on"],
        ),
    )

    for edge in edges:
        if primary_only and not edge.get("is_primary", True):
            continue
        u = edge["from_table"]
        v = edge["to_table"]
        if u == v:
            continue
        hint = JoinHint(
            from_table=u,
            to_table=v,
            on=edge["on"],
            relationship=edge["relationship"],
            notes=edge.get("notes", ""),
        )
        adjacency.setdefault(u, []).append((v, hint))
        adjacency.setdefault(v, []).append((u, hint))

    queue: deque[tuple[str, list[JoinHint]]] = deque([(source_table, [])])
    visited = {source_table}

    while queue:
        current, path = queue.popleft()
        for neighbor, hint in adjacency.get(current, []):
            if neighbor in visited:
                continue
            new_path = [*path, hint]
            if neighbor == target_table:
                return new_path
            visited.add(neighbor)
            queue.append((neighbor, new_path))

    if primary_only:
        return find_join_path(source_table, target_table, graph=data, primary_only=False)

    raise ValueError(f"No join path found between '{source_table}' and '{target_table}'.")


def find_join_paths_for_tables(
    tables: list[str],
    graph: dict[str, Any] | None = None,
) -> list[JoinHint]:
    """Collect unique join edges that connect all requested tables."""
    data = graph if graph is not None else load_join_graph()
    unique_tables = list(dict.fromkeys(tables))
    if len(unique_tables) <= 1:
        return []

    seen_keys: set[tuple[str, str, str]] = set()
    collected: list[JoinHint] = []
    anchor = unique_tables[0]
    for other in unique_tables[1:]:
        for hint in find_join_path(anchor, other, graph=data):
            key = (hint.from_table, hint.to_table, hint.on)
            if key not in seen_keys:
                seen_keys.add(key)
                collected.append(hint)
    return collected


def expand_tables_with_bridges(
    tables: list[str],
    graph: dict[str, Any] | None = None,
) -> tuple[list[str], list[str], list[JoinHint]]:
    """Expand selected tables with intermediate bridge tables and return matching join hints.

    Returns:
        Tuple of (final_sorted_tables, bridge_tables_added, join_hints_within_final_tables).
    """
    data = graph if graph is not None else load_join_graph()
    initial_set = sorted(dict.fromkeys(tables))
    if not initial_set:
        return [], [], []

    expanded_set: set[str] = set(initial_set)
    if len(initial_set) > 1:
        for hint in find_join_paths_for_tables(initial_set, graph=data):
            expanded_set.add(hint.from_table)
            expanded_set.add(hint.to_table)

    final_tables = sorted(expanded_set)
    bridge_tables = sorted(expanded_set - set(initial_set))
    relevant_hints = [
        hint
        for hint in list_join_hints(graph=data, primary_only=False)
        if hint.from_table in expanded_set and hint.to_table in expanded_set
    ]
    return final_tables, bridge_tables, relevant_hints
