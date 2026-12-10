"""Database connection and read-only query helpers for PostgreSQL."""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.errors
from dotenv import dotenv_values

logger = logging.getLogger(__name__)

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = PACKAGE_DIR / ".env"
DEFAULT_STATEMENT_TIMEOUT_MS = 30_000
REQUIRED_ENV_KEYS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")

_FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|call|do)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DbConfig:
    """PostgreSQL connection settings loaded from environment or a local fallback."""

    host: str
    port: int
    dbname: str
    user: str
    password: str = field(repr=False)


def load_db_config(env_path: Path | None = None) -> DbConfig:
    """Load credentials from OS environment variables, then a local ``.env`` fallback.

    Explicit process environment values always win, which makes Render configuration
    work directly and keeps credentials out of temporary files.
    """
    target_path = env_path or DEFAULT_ENV_PATH
    file_values = dotenv_values(target_path) if target_path.exists() else {}
    values = {
        key: str(os.environ.get(key) or file_values.get(key) or "").strip()
        for key in REQUIRED_ENV_KEYS
    }
    missing = [key for key in REQUIRED_ENV_KEYS if not values[key]]
    if missing and not target_path.exists():
        raise FileNotFoundError(
            "Missing database configuration in environment variables "
            f"({', '.join(missing)}) and no fallback .env file at '{target_path}'. "
            "Copy '.env.example' to '.env' for local development."
        )
    if missing:
        raise ValueError(
            "Missing required environment key(s) for database configuration: " + ", ".join(missing)
        )

    raw_port = values["DB_PORT"]
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f"DB_PORT must be an integer, got '{raw_port}'.") from exc

    return DbConfig(
        host=values["DB_HOST"],
        port=port,
        dbname=str(values["DB_NAME"]).strip(),
        user=values["DB_USER"],
        password=values["DB_PASSWORD"],
    )


@contextmanager
def get_readonly_connection(
    env_path: Path | None = None,
    statement_timeout_ms: int = DEFAULT_STATEMENT_TIMEOUT_MS,
) -> Iterator[Any]:
    """Yield a read-only SSL PostgreSQL connection with a 30s statement timeout."""
    config = load_db_config(env_path=env_path)
    conn = None
    try:
        conn = psycopg2.connect(
            host=config.host,
            port=config.port,
            dbname=config.dbname,
            user=config.user,
            password=config.password,
            sslmode="require",
            connect_timeout=15,
        )
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = %s;", (statement_timeout_ms,))
        yield conn
    except psycopg2.OperationalError as exc:
        logger.error("Could not connect to PostgreSQL database '%s': %s", config.dbname, exc)
        raise ConnectionError(
            f"Failed to connect to PostgreSQL host '{config.host}:{config.port}/{config.dbname}'."
        ) from exc
    finally:
        if conn is not None:
            conn.close()


def _validate_readonly_sql(sql: str) -> None:
    """Verify that a SQL string is a single read-only SELECT or WITH query."""
    stripped = re.sub(r"--.*?$|/\*.*?\*/", "", sql, flags=re.MULTILINE | re.DOTALL).strip()
    if not stripped:
        raise ValueError("Empty SQL query.")
    without_literals = re.sub(r"'(?:''|[^'])*'", "''", stripped)
    without_trailing_semi = without_literals.rstrip(";").strip()
    if ";" in without_trailing_semi:
        raise ValueError("Multiple SQL statements are not allowed.")
    lowered = without_trailing_semi.lstrip("(").lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        raise ValueError("Only SELECT (or WITH ... SELECT) queries are permitted.")
    if _FORBIDDEN_SQL_PATTERN.search(without_trailing_semi):
        raise ValueError("Query contains forbidden non-read-only SQL keywords.")


def execute_readonly_query(
    conn: Any,
    sql: str,
    params: Sequence[Any] | None = None,
) -> tuple[list[str], list[tuple[Any, ...]]]:
    """Execute a read-only SELECT query and return column names and rows."""
    _validate_readonly_sql(sql)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            columns = [desc[0] for desc in (cur.description or [])]
            rows = cur.fetchall()
            return columns, rows
    except psycopg2.errors.QueryCanceled as exc:
        conn.rollback()
        logger.error("PostgreSQL query timed out (30s limit).")
        raise TimeoutError("Database query exceeded the 30s statement_timeout.") from exc
    except psycopg2.Error as exc:
        conn.rollback()
        logger.error("PostgreSQL query failed: %s", exc)
        raise
