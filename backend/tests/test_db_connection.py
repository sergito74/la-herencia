"""Unit tests for the WC golden-rule guard in src/db/connection.py.

The most important safety property in this codebase: `execute_write`
MUST refuse outright if the target database is ever "LaHerencia" (the
protected original), regardless of how it got misconfigured.
"""

from __future__ import annotations

import pytest

from src.db import connection


def test_execute_write_refuses_target_laherencia(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "LaHerencia")
    with pytest.raises(RuntimeError, match="LaHerencia"):
        connection.execute_write("UPDATE dbo.Foo SET Bar = ? WHERE Id = ?", (1, 2))


def test_execute_write_refuses_target_laherencia_case_insensitive(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "LAHERENCIA")
    with pytest.raises(RuntimeError, match="LAHERENCIA"):
        connection.execute_write("UPDATE dbo.Foo SET Bar = ? WHERE Id = ?", (1, 2))


def test_execute_write_rejects_select(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="INSERT/UPDATE/DELETE"):
        connection.execute_write("SELECT * FROM dbo.Foo", ())


def test_execute_write_rejects_ddl_keywords(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="Forbidden keyword"):
        connection.execute_write("UPDATE dbo.Foo SET Bar = 1; DROP TABLE dbo.Foo", ())


def test_execute_write_rejects_multiple_statements(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="Multiple statements"):
        connection.execute_write("UPDATE dbo.Foo SET Bar = 1; UPDATE dbo.Foo SET Baz = 2", ())


def test_assert_read_only_allows_columns_containing_keyword_substrings():
    # TEC-013: "FuenteAlternativa"/"SubcategoriaAlternativa" contienen "ALTER" como subcadena, pero son columnas válidas.
    connection._assert_read_only(
        "SELECT m.FuenteAlternativa, m.SubcategoriaAlternativa, c.Updated FROM dbo.GanPrecioFuenteMapa m")


def test_assert_read_only_still_rejects_real_ddl_as_whole_word():
    for sql in ("SELECT 1 WHERE 1=1 ALTER TABLE x", "SELECT 1; DROP TABLE x", "UPDATE x SET y = 1"):
        with pytest.raises(ValueError):
            connection._assert_read_only(sql)


def test_execute_insert_returning_id_refuses_target_laherencia(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "LaHerencia")
    with pytest.raises(RuntimeError, match="LaHerencia"):
        connection.execute_insert_returning_id(
            "INSERT INTO dbo.Foo (Bar) OUTPUT INSERTED.Id VALUES (?)", (1,)
        )


def test_execute_insert_returning_id_rejects_non_insert(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="INSERT"):
        connection.execute_insert_returning_id("UPDATE dbo.Foo SET Bar = 1", ())


def test_execute_insert_returning_id_requires_output_clause(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="OUTPUT"):
        connection.execute_insert_returning_id("INSERT INTO dbo.Foo (Bar) VALUES (?)", (1,))


def test_execute_write_transaction_refuses_target_laherencia(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "LaHerencia")
    with pytest.raises(RuntimeError, match="LaHerencia"):
        connection.execute_write_transaction([("INSERT INTO dbo.Foo (Bar) VALUES (?)", (1,))])


def test_execute_write_transaction_rejects_non_write_statement(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="INSERT/UPDATE/DELETE"):
        connection.execute_write_transaction([("SELECT * FROM dbo.Foo", ())])


def test_execute_write_transaction_rejects_ddl_keywords(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="Forbidden keyword"):
        connection.execute_write_transaction(
            [
                ("UPDATE dbo.Foo SET Bar = 1", ()),
                ("UPDATE dbo.Foo SET Bar = 1; DROP TABLE dbo.Foo", ()),
            ]
        )


def test_execute_write_transaction_rejects_multiple_statements(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="Multiple statements"):
        connection.execute_write_transaction(
            [("UPDATE dbo.Foo SET Bar = 1; UPDATE dbo.Foo SET Baz = 2", ())]
        )


def test_execute_write_transaction_requires_at_least_one_statement(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    with pytest.raises(ValueError, match="at least one statement"):
        connection.execute_write_transaction([])


class _FakeCursor:
    """Fakes a pyodbc cursor. `fail_on_call` (1-indexed) raises on that execute()."""

    def __init__(self, fail_on_call: int | None = None):
        self.calls = 0
        self.executed = []
        self.fail_on_call = fail_on_call

    def execute(self, sql, params=()):
        self.calls += 1
        self.executed.append((sql, params))
        if self.fail_on_call is not None and self.calls == self.fail_on_call:
            raise RuntimeError("simulated failure on 2nd statement")

    def fetchone(self):
        return (42,)

    @property
    def rowcount(self):
        return 1


class _FakeConnection:
    def __init__(self, fail_on_call: int | None = None):
        self.cursor_obj = _FakeCursor(fail_on_call=fail_on_call)
        self.closed = False

    def cursor(self):
        return self.cursor_obj

    def close(self):
        self.closed = True

    # `committed`/`rolled_back` ya no vienen de `conn.commit()`/`rollback()`
    # de pyodbc (ver connection.py: `autocommit=True` + `BEGIN/COMMIT/
    # ROLLBACK TRANSACTION` explícitos por SQL) — se leen del texto de las
    # sentencias que pasaron por el cursor.
    @property
    def committed(self) -> bool:
        return any(sql == "COMMIT TRANSACTION" for sql, _ in self.cursor_obj.executed)

    @property
    def rolled_back(self) -> bool:
        return any(
            sql == "IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION" for sql, _ in self.cursor_obj.executed
        )


def test_execute_write_transaction_rolls_back_all_on_mid_batch_failure(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    fake_conn = _FakeConnection(fail_on_call=3)
    monkeypatch.setattr(connection.pyodbc, "connect", lambda *a, **kw: fake_conn)

    statements = [
        ("INSERT INTO dbo.Compras (Fecha) VALUES (?)", (1,)),
        ("INSERT INTO dbo.Det_Compras (IdCompra) VALUES (?)", (1,)),
    ]
    with pytest.raises(RuntimeError, match="simulated failure"):
        connection.execute_write_transaction(statements)

    assert fake_conn.rolled_back is True
    assert fake_conn.committed is False
    assert fake_conn.closed is True


def test_execute_write_transaction_commits_once_when_all_succeed(monkeypatch):
    monkeypatch.setattr(connection, "DATABASE", "WC")
    fake_conn = _FakeConnection()
    monkeypatch.setattr(connection.pyodbc, "connect", lambda *a, **kw: fake_conn)

    statements = [
        ("INSERT INTO dbo.Compras (Fecha) OUTPUT INSERTED.IdDeuda VALUES (?)", (1,)),
        ("INSERT INTO dbo.Det_Compras (IdCompra) VALUES (?)", (1,)),
    ]
    results = connection.execute_write_transaction(statements)

    assert results == [42, 1]
    assert fake_conn.committed is True
    assert fake_conn.rolled_back is False


def test_execute_write_transaction_supports_callable_statements_using_prior_results(monkeypatch):
    """A callable item builds its (sql, params) from results already produced in this transaction."""
    monkeypatch.setattr(connection, "DATABASE", "WC")
    fake_conn = _FakeConnection()
    monkeypatch.setattr(connection.pyodbc, "connect", lambda *a, **kw: fake_conn)

    statements = [
        ("INSERT INTO dbo.Compras (Fecha) OUTPUT INSERTED.IdDeuda VALUES (?)", (1,)),
        lambda results: (
            "INSERT INTO dbo.Det_Compras (IdCompra) VALUES (?)",
            (results[0],),
        ),
    ]
    results = connection.execute_write_transaction(statements)

    assert results == [42, 1]
    assert fake_conn.cursor_obj.executed[-2] == (
        "INSERT INTO dbo.Det_Compras (IdCompra) VALUES (?)",
        connection._coerce_params((42,)),
    )
    assert fake_conn.committed is True


# --- 052 FR-024: bloqueo de Ganadería ---------------------------------------------------


def _recursos(monkeypatch):
    from contextlib import contextmanager

    usados = []

    @contextmanager
    def falso(recurso, mensaje, timeout_ms=10000):
        usados.append(recurso)
        yield

    monkeypatch.setattr(connection, "_applock_transaction", falso)
    return usados


def test_ganaderia_transaction_recursos_permitidos(monkeypatch):
    usados = _recursos(monkeypatch)
    with connection.ganaderia_transaction("valuacion", 2025):
        pass
    with connection.ganaderia_transaction("sanidad"):
        pass
    with connection.ganaderia_transaction("recuento-stock"):
        pass
    assert usados == ["LaHerencia:ganaderia:valuacion:2025", "LaHerencia:ganaderia:sanidad", "LaHerencia:stock:recuento"]


@pytest.mark.parametrize("operacion,ejercicio", [("otra", None), ("valuacion", None), ("valuacion", "2025"),
                                                 ("valuacion", True), ("valuacion", 99999)])
def test_ganaderia_transaction_rechaza_recursos_no_permitidos(monkeypatch, operacion, ejercicio):
    usados = _recursos(monkeypatch)
    with pytest.raises(ValueError):
        with connection.ganaderia_transaction(operacion, ejercicio):
            pass
    assert usados == []
