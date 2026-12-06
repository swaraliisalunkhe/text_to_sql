"""Deterministic case-insensitive value lookup against data/value_index.json."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

try:
    from .models import ValueHint
except ImportError:
    from models import ValueHint

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_VALUE_INDEX_PATH = PACKAGE_DIR / "data" / "value_index.json"

# Generic prose words that match stage/status values but usually denote metrics or verbs
# unless written in exact canonical uppercase/title-case or with explicit status context.
AMBIGUOUS_PROSE_STATUS_TERMS: frozenset[str] = frozenset(
    {
        "active",
        "done",
        "exception",
        "lead",
        "payout",
        "ready",
        "top-up",
    }
)


def load_value_index(path: Path | None = None) -> dict[str, Any]:
    """Load the generated value index JSON file from disk."""
    target = path or DEFAULT_VALUE_INDEX_PATH
    if not target.exists():
        raise FileNotFoundError(
            f"Value index file not found at '{target}'. Run scripts/extract_values.py first."
        )
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def lookup_value(
    term: str,
    index: dict[str, Any] | None = None,
) -> list[ValueHint]:
    """Resolve a single term case-insensitively to matching table.column hints."""
    data = index if index is not None else load_value_index()
    norm = term.strip().lower()
    if not norm:
        return []
    entries = data.get("value_to_columns", {}).get(norm, [])
    return [
        ValueHint(
            query_term=term.strip(),
            matched_value=entry["canonical_value"],
            table=entry["table"],
            column=entry["column"],
            canonical_value=entry["canonical_value"],
            case_note=entry.get("case_note", ""),
        )
        for entry in entries
    ]


def find_value_hints_in_question(
    question: str,
    index: dict[str, Any] | None = None,
    min_term_length: int = 3,
    filter_ambiguous_prose: bool = False,
) -> list[ValueHint]:
    """Find categorical values from value_index.json mentioned in a natural-language question."""
    data = index if index is not None else load_value_index()
    value_map: dict[str, list[dict[str, str]]] = data.get("value_to_columns", {})
    if not question.strip() or not value_map:
        return []

    lowered_question = question.lower()
    hints: list[ValueHint] = []
    seen: set[tuple[str, str, str]] = set()

    for norm_val in sorted(value_map):
        if len(norm_val) < min_term_length:
            # Match 2-char codes (e.g. 'IO', 'PR') only in exact canonical case in prose.
            for entry in value_map[norm_val]:
                canonical = entry["canonical_value"]
                if len(canonical) < 2:
                    continue
                exact_pattern = r"(?<![A-Za-z0-9_-])" + re.escape(canonical) + r"(?![A-Za-z0-9_-])"
                if re.search(exact_pattern, question):
                    dedup_key = (entry["table"], entry["column"], canonical)
                    if dedup_key not in seen:
                        seen.add(dedup_key)
                        hints.append(
                            ValueHint(
                                query_term=canonical,
                                matched_value=canonical,
                                table=entry["table"],
                                column=entry["column"],
                                canonical_value=canonical,
                                case_note=entry.get("case_note", ""),
                            )
                        )
            continue

        pattern = r"(?<![a-z0-9_-])" + re.escape(norm_val) + r"(?![a-z0-9_-])"
        if re.search(pattern, lowered_question):
            for entry in value_map[norm_val]:
                canonical = entry["canonical_value"]
                col = entry["column"]
                if (
                    filter_ambiguous_prose
                    and norm_val in AMBIGUOUS_PROSE_STATUS_TERMS
                    and col in {"stage", "stage_status", "file_status", "origin_type"}
                ):
                    # Require exact canonical match (e.g. 'PAYOUT', 'LEAD', 'Top-Up')
                    # rather than generic lowercase prose ('payout', 'ready', 'active').
                    exact_pat = r"(?<![A-Za-z0-9_-])" + re.escape(canonical) + r"(?![A-Za-z0-9_-])"
                    if not re.search(exact_pat, question):
                        continue
                dedup_key = (entry["table"], col, canonical)
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                hints.append(
                    ValueHint(
                        query_term=norm_val,
                        matched_value=canonical,
                        table=entry["table"],
                        column=col,
                        canonical_value=canonical,
                        case_note=entry.get("case_note", ""),
                    )
                )
    return hints
