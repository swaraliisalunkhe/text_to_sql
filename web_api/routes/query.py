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

from sql_generation import TextToSQLEngine, answer_question
from sql_generation.executor import PostgresExecutor
from sql_generation.llm_client import GeminiClient, MissingConfigError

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
    try:
        response.headers["X-RateLimit-Limit"] = str(QUERY_RATE_LIMIT)
        executor = PostgresExecutor()
        llm_client = GeminiClient()
        engine = TextToSQLEngine(llm_client, executor, dialect="postgres")
        result_dict = answer_question(question, engine).to_dict()
        return {
            "source": "live_execution",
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
