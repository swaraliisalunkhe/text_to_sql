"""FastAPI application exposing Member 1-4 modules for Render deployment."""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_allowed_origins
from .routes import database, evaluation, health, query, retrieval

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("web_api")

app = FastAPI(
    title="Microfinance Text-to-SQL Analytics API",
    description="Unified API exposing Member 1 schema metadata, Member 3 deterministic retrieval, Member 2 SQL generation, and Member 4 evaluation reports.",
    version="1.0.0",
)

# Wildcard origins are intentionally opt-in.  Render production deployments should
# set CORS_ORIGINS to the exact Vercel/custom frontend origin(s).
cors_regex = os.environ.get("CORS_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_origin_regex=cors_regex,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(database.router, prefix="/api/database", tags=["database"])
app.include_router(retrieval.router, prefix="/api", tags=["retrieval"])
app.include_router(query.router, prefix="/api", tags=["query"])
app.include_router(evaluation.router, prefix="/api/evaluation", tags=["evaluation"])


@app.get("/")
def root() -> dict:
    return {
        "service": "Microfinance Text-to-SQL Analytics API",
        "health": "/api/health",
        "docs": "/docs",
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "An unexpected server error occurred.",
        },
    )
