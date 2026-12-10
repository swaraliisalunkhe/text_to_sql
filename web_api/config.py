"""Configuration and safe status helpers for the unified Text-to-SQL API."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import dotenv_values

WEB_API_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEB_API_DIR.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DB_REQUIRED_KEYS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")


def get_allowed_origins() -> list[str]:
    """Return explicit CORS origins plus local development defaults.

    Production frontends must be listed in ``CORS_ORIGINS``; no deployment-wide
    Vercel wildcard is enabled by default.
    """
    defaults = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    raw = os.environ.get("CORS_ORIGINS", "").strip()
    if not raw:
        return defaults
    extra = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return list(dict.fromkeys([*defaults, *extra]))


def get_config_status() -> dict:
    """Return safe boolean configuration status without exposing any secret values."""
    gemini_configured = bool(os.environ.get("GEMINI_API_KEY", "").strip())

    db_env_path = PROJECT_ROOT / "schema_retrieval" / ".env"
    db_values = dotenv_values(db_env_path) if db_env_path.exists() else {}
    missing_db_keys = [
        key
        for key in DB_REQUIRED_KEYS
        if not (str(os.environ.get(key) or db_values.get(key) or "")).strip()
    ]
    db_configured = len(missing_db_keys) == 0

    missing_config: list[str] = []
    if not gemini_configured:
        missing_config.append("GEMINI_API_KEY")
    missing_config.extend(missing_db_keys)

    return {
        "api_available": True,
        "retrieval_available": (PROJECT_ROOT / "schema_retrieval" / "data" / "schema_cards.json").is_file(),
        "gemini_configured": gemini_configured,
        "db_configured": db_configured,
        "query_execution_available": gemini_configured and db_configured,
        "missing_config": missing_config,
        "db_env_file_present": db_env_path.exists(),
    }
