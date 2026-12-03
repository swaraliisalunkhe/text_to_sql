"""Optional, OFF-by-default Gemini table fallback using schema cards only (never DB data)."""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

logger = logging.getLogger(__name__)

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = PACKAGE_DIR / ".env"
DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"


def _resolve_gemini_api_key(env_path: Path | None = None) -> str:
    """Read GEMINI_API_KEY from env or schema_retrieval/.env without logging secrets."""
    from_env = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if from_env:
        return from_env
    target = env_path or DEFAULT_ENV_PATH
    if target.exists():
        values = dotenv_values(target)
        return (values.get("GEMINI_API_KEY") or "").strip()
    return ""


def _build_schema_only_prompt(question: str, schema_cards: dict[str, Any]) -> str:
    """Build a prompt from table descriptions and column metadata only (never data)."""
    tables_dict = schema_cards.get("tables", {})
    lines = [
        "You are selecting relevant PostgreSQL tables for a microfinance text-to-SQL system.",
        'Return JSON only: {"tables": ["table_name", ...]}. Prefer higher recall over omission.',
        "",
        "Available tables:",
    ]
    for table_name in sorted(tables_dict):
        card = tables_dict[table_name]
        cols = ", ".join(f"{col['name']} ({col['type']})" for col in card.get("columns", []))
        lines.append(f"- {table_name}: {card.get('description', '')} Columns: {cols}")
    lines.extend(["", f"Question: {question}"])
    return "\n".join(lines)


def _call_gemini_api(prompt: str, api_key: str, model: str) -> str:
    """Invoke the Gemini generateContent REST endpoint."""
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    candidates = payload.get("candidates", [])
    if not candidates:
        return "{}"
    parts = candidates[0].get("content", {}).get("parts", [])
    return str(parts[0].get("text", "{}")) if parts else "{}"


def suggest_tables_with_gemini(
    question: str,
    schema_cards: dict[str, Any],
    *,
    enabled: bool = False,
    env_path: Path | None = None,
    model: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    """Optionally ask Gemini which tables are needed using schema cards only.

    Disabled by default (`enabled=False`). When enabled without `GEMINI_API_KEY`,
    logs a clear skip message and returns an empty suggestion safely.
    """
    if not enabled:
        return {
            "enabled": False,
            "skipped": True,
            "reason": "Optional LLM fallback is disabled by default.",
            "tables": [],
        }

    api_key = _resolve_gemini_api_key(env_path=env_path)
    if not api_key:
        msg = "GEMINI_API_KEY is missing; skipping optional Gemini table fallback."
        logger.warning(msg)
        return {
            "enabled": True,
            "skipped": True,
            "reason": msg,
            "tables": [],
        }

    known_tables = set(schema_cards.get("tables", {}).keys())
    prompt = _build_schema_only_prompt(question, schema_cards)
    try:
        raw_text = _call_gemini_api(prompt, api_key=api_key, model=model)
        parsed = json.loads(raw_text)
        suggested = [
            tbl for tbl in parsed.get("tables", []) if isinstance(tbl, str) and tbl in known_tables
        ]
        return {
            "enabled": True,
            "skipped": False,
            "reason": None,
            "tables": sorted(dict.fromkeys(suggested)),
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Optional Gemini fallback failed safely: %s", exc)
        return {
            "enabled": True,
            "skipped": True,
            "reason": f"Gemini fallback request failed: {type(exc).__name__}",
            "tables": [],
        }
