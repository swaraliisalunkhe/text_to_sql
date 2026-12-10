"""Live SQL generation and execution endpoint wrapping sql_generation."""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from schema_retrieval import retrieve as base_retrieve
from sql_generation import TextToSQLEngine, answer_question
from sql_generation.executor import PostgresExecutor
from sql_generation.llm_client import GeminiClient, MissingConfigError
from sql_generation.pipeline import retrieve_full_schema as base_retrieve_full_schema

from ..answer_formatter import format_answer
from ..config import get_config_status

logger = logging.getLogger("web_api.query")
router = APIRouter()

QUERY_RATE_LIMIT = max(1, int(os.environ.get("QUERY_RATE_LIMIT_PER_MINUTE", "10")))
QUERY_MAX_CONCURRENCY = max(1, int(os.environ.get("QUERY_MAX_CONCURRENCY", "2")))
_query_slots = threading.BoundedSemaphore(QUERY_MAX_CONCURRENCY)
_rate_lock = threading.Lock()
_request_times: dict[str, deque[float]] = defaultdict(deque)


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)


def _sanitize_error(message: str) -> str:
    """Strip any accidental host/URI/credential patterns from error text."""
    cleaned = re.sub(r"postgres(?:ql)?://[^\s]+", "[database-uri]", message, flags=re.IGNORECASE)
    cleaned = re.sub(r"AIza[0-9A-Za-z\-_]{20,}", "[redacted-key]", cleaned)
    return cleaned.strip()


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_rate_limit(client: str) -> int | None:
    """Return retry seconds when this client exceeds the one-minute request budget."""
    now = time.monotonic()
    with _rate_lock:
        attempts = _request_times[client]
        while attempts and now - attempts[0] >= 60:
            attempts.popleft()
        if len(attempts) >= QUERY_RATE_LIMIT:
            return max(1, int(60 - (now - attempts[0])))
        attempts.append(now)
    return None


def _enrich_retrieval_metadata(retrieval_meta: dict, ctx: dict | None) -> dict:
    """Attach selected columns, join hints, rules, and value hints from the used RetrievalContext."""
    if not ctx:
        return retrieval_meta
    enriched = dict(retrieval_meta)
    enriched["columns_by_table"] = {
        t["name"]: [c["name"] for c in t.get("columns", [])]
        for t in ctx.get("tables", [])
    }
    enriched["join_hints"] = [
        {"on": j.get("on", ""), "relationship": j.get("relationship", ""), "notes": j.get("notes", "")}
        for j in ctx.get("join_hints", [])
    ]
    enriched["rules"] = [
        {"id": r.get("id", ""), "category": r.get("category", ""), "text": r.get("text", "")}
        for r in ctx.get("rules", [])
    ]
    enriched["value_hints"] = [
        {
            "query_term": v.get("query_term", ""),
            "table": v.get("table", ""),
            "column": v.get("column", ""),
            "canonical_value": v.get("canonical_value", ""),
        }
        for v in ctx.get("value_hints", [])
    ]
    debug = ctx.get("debug") or {}
    enriched["intent_flags"] = list(debug.get("intent_flags") or [])
    enriched["bridge_tables_added"] = list(debug.get("bridge_tables_added") or [])
    return enriched


@router.post("/query")
def run_sql_query(payload: QueryRequest, request: Request, response: Response) -> dict:
    """Execute Member 3 retrieval + Member 2 Gemini SQL generation & read-only Postgres execution."""
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question must not be empty.")

    retry_after = _check_rate_limit(_client_key(request))
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many query requests. Please retry shortly.",
            headers={"Retry-After": str(retry_after)},
        )

    status = get_config_status()
    if not status["query_execution_available"]:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "missing_configuration",
                "message": (
                    "Live SQL execution requires both Gemini API and read-only PostgreSQL "
                    "credentials configured on the server."
                ),
                "missing_config": status["missing_config"],
                "gemini_configured": status["gemini_configured"],
                "db_configured": status["db_configured"],
            },
        )

    executor = None
    if not _query_slots.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail="The live query service is busy. Please retry shortly.",
            headers={"Retry-After": "5"},
        )
    captured_contexts: list[dict] = []

    def _capturing_retrieve(q: str) -> dict:
        ctx = base_retrieve(q)
        captured_contexts.append(ctx)
        return ctx

    def _capturing_full_schema(q: str) -> dict:
        ctx = base_retrieve_full_schema(q)
        captured_contexts.append(ctx)
        return ctx

    try:
        response.headers["X-RateLimit-Limit"] = str(QUERY_RATE_LIMIT)
        executor = PostgresExecutor()
        llm_client = GeminiClient()
        engine = TextToSQLEngine(llm_client, executor, dialect="postgres")
        result_dict = answer_question(
            question,
            engine,
            retrieve_fn=_capturing_retrieve,
            full_schema_fn=_capturing_full_schema,
        ).to_dict()
        last_ctx = captured_contexts[-1] if captured_contexts else None
        result_dict["retrieval"] = _enrich_retrieval_metadata(
            result_dict.get("retrieval") or {},
            last_ctx,
        )
        answer = format_answer(result_dict, max_rows=engine.max_rows)
        return {
            "source": "live_execution",
            "answer": answer,
            "result": result_dict,
        }
    except MissingConfigError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "missing_configuration",
                "message": _sanitize_error(str(exc)),
                "missing_config": status["missing_config"],
            },
        ) from exc
    except (ConnectionError, FileNotFoundError) as exc:
        logger.warning("Database connection error: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={
                "error": "database_unavailable",
                "message": _sanitize_error(str(exc)),
            },
        ) from exc
    except Exception as exc:
        logger.exception("SQL generation pipeline error")
        raise HTTPException(
            status_code=502,
            detail={
                "error": "pipeline_error",
                "message": _sanitize_error(str(exc)),
            },
        ) from exc
    finally:
        if executor is not None:
            executor.close()
        _query_slots.release()
