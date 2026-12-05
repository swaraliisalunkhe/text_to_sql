from typing import Protocol


class SQLExecutionError(Exception):
    pass


class Executor(Protocol):
    def dry_run(self, sql: str) -> None: ...
    def execute(self, sql: str, max_rows: int = 1000) -> tuple[list, list]: ...


LOST_MARKERS = (
    "connection already closed",
    "server closed the connection",
    "terminating connection",
    "ssl syscall",
    "connection not open",
    "connection reset",
)


def connection_lost(exc: BaseException, conn=None) -> bool:
    """True if the DB connection died (idle timeout, network drop) rather than the SQL being wrong.
    A statement timeout or bad SQL is NOT a lost connection."""
    if conn is not None and getattr(conn, "closed", 0):
        return True
    return type(exc).__name__ == "InterfaceError" or any(
        m in str(exc).lower() for m in LOST_MARKERS
    )


class PostgresExecutor:
    """Read-only PostgreSQL executor. Reuses schema_retrieval.db (SSL, read-only
    session, timeout, credentials from schema_retrieval/.env).
    dry_run = EXPLAIN, which catches bad columns/tables/syntax without running the query.
    If the connection dies while idle (e.g. during a long LLM rate-limit wait), it reconnects
    once and retries the call."""

    def __init__(self, env_path=None):
        self._env_path = env_path
        self._cm = None
        self.conn = None
        self._open()

    def _open(self):
        from schema_retrieval.db import get_readonly_connection

        self._cm = get_readonly_connection(env_path=self._env_path)
        self.conn = self._cm.__enter__()

    def _reconnect(self):
        try:
            self._cm.__exit__(None, None, None)
        except Exception:
            pass
        self._open()

    def _safe_rollback(self):
        try:
            self.conn.rollback()
        except Exception:
            pass

    def _with_reconnect(self, fn):
        if getattr(self.conn, "closed", 0):
            self._reconnect()
        try:
            return fn()
        except Exception as e:
            if connection_lost(e, self.conn):
                self._reconnect()
                return fn()
            raise

    def close(self):
        try:
            self._cm.__exit__(None, None, None)
        except Exception:
            pass

    def dry_run(self, sql: str) -> None:
        def _go():
            with self.conn.cursor() as cur:
                cur.execute("EXPLAIN " + sql)
            self.conn.rollback()

        try:
            self._with_reconnect(_go)
        except Exception as e:
            self._safe_rollback()
            raise SQLExecutionError(str(e).strip()) from e

    def execute(self, sql: str, max_rows: int = 1000):
        from schema_retrieval.db import execute_readonly_query

        def _go():
            cols, rows = execute_readonly_query(self.conn, sql)
            return cols, [list(r) for r in rows[:max_rows]]

        try:
            return self._with_reconnect(_go)
        except Exception as e:
            self._safe_rollback()
            raise SQLExecutionError(str(e).strip()) from e


class SQLiteExecutor:
    """Local fallback for development / tests (no cloud needed)."""

    def __init__(self, db_path: str):
        import sqlite3

        self.conn = sqlite3.connect(db_path)

    def dry_run(self, sql: str) -> None:
        try:
            self.conn.execute(f"EXPLAIN {sql}")
        except Exception as e:
            raise SQLExecutionError(str(e)) from e

    def execute(self, sql: str, max_rows: int = 1000):
        try:
            cur = self.conn.execute(sql)
            cols = [d[0] for d in cur.description or []]
            return cols, [list(r) for r in cur.fetchmany(max_rows)]
        except Exception as e:
            raise SQLExecutionError(str(e)) from e
