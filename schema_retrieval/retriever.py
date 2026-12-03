"""Public retrieval API delegating to the deterministic Day 2 selector."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

try:
    from .selector import DATA_DIR, SelectorConfig, select_context
except ImportError:
    from selector import DATA_DIR, SelectorConfig, select_context

logger = logging.getLogger(__name__)


def retrieve(
    question: str,
    data_dir: Path | None = None,
    config: SelectorConfig | None = None,
) -> dict[str, Any]:
    """Return relevant schema cards, join hints, rules, value hints, and examples.

    Preserves the Day 1 output contract while using deterministic keyword/glossary
    scoring, case-aware value linking, intent detection, join-path expansion,
    rule filtering, top-k example selection, and a full-schema confidence fallback.
    """
    context = select_context(
        question=question,
        data_dir=data_dir or DATA_DIR,
        config=config,
    )
    logger.debug(
        "Retrieved context (mode=%s, tables=%d, rules=%d, examples=%d, confidence=%.3f).",
        context.debug.mode,
        context.debug.table_count,
        context.debug.rule_count,
        context.debug.example_count,
        context.confidence,
    )
    return context.model_dump()
