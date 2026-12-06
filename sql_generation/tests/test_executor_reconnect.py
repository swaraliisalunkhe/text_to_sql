import contextlib

import pytest

from sql_generation.executor import PostgresExecutor, SQLExecutionError, connection_lost


class InterfaceError(Exception):  # same class name psycopg2 uses
    pass


class FakeConn:
    def __init__(self, dies_on_first_use=False):
        self.dies = dies_on_first_use
        self.closed = 0
        self.uses = 0

    def cursor(self):
        conn = self

        class Cur(contextlib.AbstractContextManager):
            def __exit__(self, *a):
                return False

            def execute(self, sql):
                conn.uses += 1
                if conn.dies:
                    conn.closed = 2
                    raise InterfaceError("connection already closed")

        return Cur()

    def rollback(self):
        if self.closed:
            raise InterfaceError("connection already closed")


@pytest.fixture
def patched(monkeypatch):
    conns = [FakeConn(dies_on_first_use=True), FakeConn()]
    opened = []

    @contextlib.contextmanager
    def fake_get(env_path=None):
        c = conns[len(opened)]
        opened.append(c)
        yield c

    monkeypatch.setattr("schema_retrieval.db.get_readonly_connection", fake_get)
    return opened


def test_connection_lost_detection():
    assert connection_lost(InterfaceError("x"))
    assert connection_lost(RuntimeError("server closed the connection unexpectedly"))
    assert not connection_lost(RuntimeError('column "x" does not exist'))
    assert not connection_lost(RuntimeError("canceling statement due to statement timeout"))


def test_dry_run_reconnects_after_dead_connection(patched):
    ex = PostgresExecutor()
    ex.dry_run("SELECT 1")  # first connection dies -> reconnect -> succeeds
    assert len(patched) == 2 and patched[1].uses == 1


def test_real_sql_errors_are_not_treated_as_lost_connection(monkeypatch, patched):
    ex = PostgresExecutor()
    ex._reconnect()  # move to the healthy connection

    def boom(self, sql):
        raise RuntimeError('column "bad" does not exist')

    monkeypatch.setattr(
        FakeConn,
        "cursor",
        lambda self: (_ for _ in ()).throw(RuntimeError('column "bad" does not exist')),
    )
    before = len(patched)
    with pytest.raises(SQLExecutionError):
        ex.dry_run("SELECT bad")
    assert len(patched) == before  # no pointless reconnect
