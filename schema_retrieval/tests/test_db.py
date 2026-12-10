"""Offline unit tests for database configuration and read-only SQL guards."""

from __future__ import annotations

from pathlib import Path

import pytest

from db import _validate_readonly_sql, load_db_config


def test_load_db_config_missing_env_raises_clear_error(tmp_path: Path, monkeypatch) -> None:
    """Missing .env produces a clear FileNotFoundError mentioning .env.example."""
    with pytest.raises(FileNotFoundError, match=r"\.env\.example"):
        load_db_config(env_path=tmp_path / "missing.env")


def test_load_db_config_prefers_operating_system_environment(tmp_path: Path, monkeypatch) -> None:
    """Render-style process variables override a conflicting local fallback file."""
    fallback = tmp_path / ".env"
    fallback.write_text(
        "DB_HOST=file-host\nDB_PORT=5432\nDB_NAME=file-db\nDB_USER=file-user\nDB_PASSWORD=file-password\n",
        encoding="utf-8",
    )
    values = {"DB_HOST": "env-host", "DB_PORT": "6543", "DB_NAME": "env-db", "DB_USER": "env-user", "DB_PASSWORD": "env-password"}
    for key, value in values.items():
        monkeypatch.setenv(key, value)

    config = load_db_config(env_path=fallback)
    assert (config.host, config.port, config.dbname, config.user, config.password) == (
        "env-host", 6543, "env-db", "env-user", "env-password"
    )


def test_load_db_config_rejects_missing_keys_and_bad_port(tmp_path: Path) -> None:
    """Incomplete or malformed .env raises ValueError without exposing secrets."""
    incomplete = tmp_path / ".env"
    incomplete.write_text("DB_HOST=localhost\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing required environment key"):
        load_db_config(env_path=incomplete)

    bad_port = tmp_path / "bad_port.env"
    bad_port.write_text(
        "DB_HOST=localhost\nDB_PORT=abc\nDB_NAME=db\nDB_USER=u\nDB_PASSWORD=placeholder\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="DB_PORT must be an integer"):
        load_db_config(env_path=bad_port)


def test_validate_readonly_sql_allows_select_and_blocks_mutations() -> None:
    """Read-only SQL validator permits SELECT/WITH and blocks DML/DDL."""
    _validate_readonly_sql("SELECT 'DO' AS code, created_ts FROM group_loans;")
    _validate_readonly_sql("WITH cte AS (SELECT 1) SELECT * FROM cte;")

    for bad_sql in [
        "DELETE FROM group_loans;",
        "UPDATE staff SET position = 'GO';",
        "SELECT 1; DROP TABLE outlets;",
        "INSERT INTO outlets VALUES ('X');",
    ]:
        with pytest.raises(ValueError):
            _validate_readonly_sql(bad_sql)
