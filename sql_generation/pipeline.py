"""End-to-end glue: Member 3's retriever -> Member 2's engine (+ full-schema escalation)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from schema_retrieval import retrieve
from schema_retrieval.selector import SelectorConfig

from .context import format_extras, format_schema
from .engine import TextToSQLEngine
from .models import SQLResult

FULL_SCHEMA_MODES = {"fallback_full_schema", "baseline_full_schema"}
LOW_CONFIDENCE = 0.5


def retrieve_full_schema(question: str) -> dict[str, Any]:
    """Member 3's retriever forced to return all 7 tables (baseline mode)."""
    return retrieve(question, config=SelectorConfig(use_baseline=True))


def _retrieval_info(ctx: dict, escalated: bool) -> dict:
    return {
        "mode": ctx["debug"]["mode"],
        "confidence": ctx["confidence"],
        "low_confidence": ctx["confidence"] < LOW_CONFIDENCE,
        "tables": [t["name"] for t in ctx["tables"]],
        "escalated": escalated,
    }


def _run(engine: TextToSQLEngine, question: str, ctx: dict) -> SQLResult:
    return engine.run(question, format_schema(ctx), format_extras(ctx))


def answer_question(
    question: str,
    engine: TextToSQLEngine,
    retrieve_fn: Callable[[str], dict] = retrieve,
    full_schema_fn: Callable[[str], dict] = retrieve_full_schema,
    escalate_to_full_schema: bool = True,
) -> SQLResult:
    """Retrieve context, generate/validate/run SQL, and self-correct.

    If every attempt fails and the retriever had NOT already returned the full schema,
    retry once with all 7 tables (the retriever may have missed a needed table).
    """
    ctx = retrieve_fn(question)
    result = _run(engine, question, ctx)
    result.retrieval = _retrieval_info(ctx, escalated=False)

    can_escalate = ctx["debug"]["mode"] not in FULL_SCHEMA_MODES
    if result.success or not escalate_to_full_schema or not can_escalate:
        return result

    ctx2 = full_schema_fn(question)
    second = _run(engine, question, ctx2)
    # Merge bookkeeping so cost/latency/attempt counts cover both rounds.
    second.attempts = result.attempts + second.attempts
    second.llm_calls += result.llm_calls
    second.prompt_tokens += result.prompt_tokens
    second.output_tokens += result.output_tokens
    second.latency_s += result.latency_s
    second.retrieval = _retrieval_info(ctx2, escalated=True)
    second.retrieval["first_round_tables"] = result.retrieval["tables"]
    return second
