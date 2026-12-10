"""Deterministic schema retrieval endpoint wrapping schema_retrieval.retrieve."""

from __future__ import annotations

import json
import time
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from schema_retrieval import retrieve
from schema_retrieval.selector import SelectorConfig

router = APIRouter()


class RetrieveRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    mode: Literal["default", "baseline"] = "default"


@router.post("/retrieve")
def run_retrieval(payload: RetrieveRequest) -> dict:
    """Execute the deterministic Python schema_retrieval.retrieve(question) engine."""
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question must not be empty.")

    t0 = time.perf_counter()
    config = SelectorConfig(use_baseline=True) if payload.mode == "baseline" else None
    result = retrieve(question, config=config)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    serialized = json.dumps(result)
    approx_tokens = round(len(serialized) / 4.0, 2)

    return {
        "source": "offline_retrieval",
        "latency_ms": latency_ms,
        "approx_tokens": approx_tokens,
        "token_approximation_note": "Approximate tokens computed deterministically as len(serialized_json) / 4.",
        "result": result,
    }
