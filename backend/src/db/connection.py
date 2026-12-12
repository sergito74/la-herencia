"""SQL Server access shared across feature modules.

**Regla de oro (actualizada 2026-09-25, corte a producción)**: la
aplicación trabaja exclusivamente contra `WC`, que dejó de ser una
copia de trabajo descartable el 2026-09-25: es la base de **producción**
de acá en adelante (Constitución, Amendment 1.4.0). `LaHerencia` (la
base original, enlazada por Access) queda congelada — Access ya no se
usa para carga real, y `LaHerencia` NUNCA se escribe desde este código
(solo se leyó, puntualmente y de forma aislada, para la verificación de
saldos de la feature 020). `fetch_all`/`fetch_one` siguen siendo de solo
lectura (para `WC` también, salvo que se use `execute_write`
explícitamente), y `execute_write` se niega en tiempo de ejecución a
operar contra cualquier base que no sea `WC` (ver `_assert_target_is_wc`).
Esto convierte la regla de negocio en una barrera de código, no solo en
una convención — el nombre "WC" quedó como identificador histórico de
la base, ya no describe su rol.

Uses the pre-configured ODBC DSN ``SQL_LaHerencia`` (Trusted_Connection).
No credentials are hard-coded or logged.
"""

from __future__ import annotations

import os
import re
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from datetime import date
from decimal import Decimal

import pyodbc

from src.db.params import as_sql_datetime

DSN = os.environ.get("LA_HERENCIA_DSN", "SQL_LaHerencia")
DATABASE = os.environ.get("LA_HERENCIA_DATABASE", "WC")
CONNECTION_STRING = f"DSN={DSN};Trusted_Connection=Yes;DATABASE={DATABASE}"

_reconciliation_connection: ContextVar = ContextVar("reconciliation_connection", default=None)


@contextmanager
def reconciliation_transaction():
    """026: lectura/revalidación/escritura atómicas entre Tesorería y Tarjetas.

    Recurso fijo, sin SQL externo. Serializa solo las confirmaciones; las
    lecturas normales siguen independientes. La transacción exterior es dueña.
    """
    with _applock_transaction(
        "LaHerencia:conciliacion-documental", "Otra conciliación está en curso. Volvé a intentar."
    ):
        yield


@contextmanager
def integracion_pagos_transaction():
    """056 T007: lectura y escritura en una sola transacción para la propagación de pagos.

    Toma el mismo bloqueo que la conciliación documental (026) y uno propio de 056, en ese orden fijo, así una
    conciliación y una propagación nunca corren a la vez sobre los mismos documentos. Dentro, `fetch_all`/`fetch_one`
    y las escrituras usan la conexión de la transacción (ven lo recién escrito). Si ya hay una transacción abierta
    (la propagación llamada desde una conciliación), se suma a esa.
    """
    with _applock_transaction(
        ("LaHerencia:conciliacion-documental", "LaHerencia:integracion-pagos"),
        "Hay otra conciliación o propagación de pagos en curso. Volvé a intentar.",
    ):
        yield


# TEC-004 (013): un recurso fijo por banco; nunca se arma con datos del usuario.
_RECURSOS_CARGA_RESUMEN = {
    "bna": "LaHerencia:carga-resumen:bna",
    "galicia": "LaHerencia:carga-resumen:galicia",
}


@contextmanager
def bank_statement_import_transaction(banco: str):
    """013/TEC-004: detección de duplicados + inserción + carga + vínculos atómicos.

    Toma `sp_getapplock` exclusivo por banco *antes* de leer los existentes,
    y comparte la conexión/transacción (vía `_reconciliation_connection`) con
    `fetch_all` y `execute_write_transaction`. Dos confirmaciones del mismo
    banco se serializan; bancos distintos no se bloquean entre sí.
    """
    recurso = _RECURSOS_CARGA_RESUMEN.get(banco)
    if recurso is None:
        raise ValueError(f"Banco desconocido: {banco}")
    with _applock_transaction(recurso, "Otra carga de este banco está en curso. Volvé a intentar."):
        yield


_OPERACIONES_GANADERIA = ("valuacion", "sanidad", "recuento-stock", "agenda", "agenda-cierre")

_RECURSO_AGENDA = "LaHerencia:ganaderia:agenda"

# TEC-016 (052): una aplicación sanitaria y una baja de stock ordinaria descuentan el mismo stock de
# insumos. Comparten este recurso para que la lectura de existencia y la escritura de la baja se
# serialicen entre ambas vías (y entre dos bajas ordinarias), sin que una lea existencia obsoleta.
_RECURSO_SANIDAD = "LaHerencia:ganaderia:sanidad"


@contextmanager
def ganaderia_transaction(operacion: str, ejercicio: int | None = None):
    """052 FR-024: lectura + decisión + escritura atómicas en Ganadería (y recuento de stock, T091).

    Recursos fijos de una lista permitida; el ejercicio solo se acepta como entero
    (nunca texto del usuario). Mismo patrón que `bank_statement_import_transaction`.
    """
    if operacion not in _OPERACIONES_GANADERIA:
        raise ValueError(f"Operación de bloqueo desconocida: {operacion}")
    if operacion == "valuacion":
        if not isinstance(ejercicio, int) or isinstance(ejercicio, bool) or not 1900 <= ejercicio <= 9999:
            raise ValueError("La valuación necesita un ejercicio válido")
        recurso = f"LaHerencia:ganaderia:valuacion:{ejercicio}"
    elif operacion == "sanidad":
        recurso = _RECURSO_SANIDAD
    elif operacion == "agenda":
        # 053: las escrituras puramente de agenda (crear, cambiar estado, reprogramar, anular) se serializan
        # con un recurso propio, sin contender con la carga sanitaria.
        recurso = _RECURSO_AGENDA
    elif operacion == "agenda-cierre":
        # 053 R2: el cierre de una tarea escribe la agenda (misma GanTarea que tocan las demás mutaciones) y
        # además el 052 (trabajo/observado, con su baja de stock). Toma los dos recursos en una sola
        # transacción para serializarse tanto contra las mutaciones de agenda como contra las escrituras de
        # Sanidad. Orden fijo agenda→sanidad (ninguna vía toma sanidad→agenda), así no hay interbloqueo.
        recurso = (_RECURSO_AGENDA, _RECURSO_SANIDAD)
    else:
        recurso = "LaHerencia:stock:recuento"
    with _applock_transaction(recurso, "Otra persona está grabando lo mismo en este momento. Volvé a intentar."):
        yield


@contextmanager
def stock_baja_transaction():
    """TEC-016 (052): serializa la lectura de existencia + escritura de una baja de stock.

    Toma el mismo recurso que `ganaderia_transaction("sanidad")` para que una baja ordinaria y la baja
    que genera una aplicación sanitaria no corran a la vez sobre el mismo stock. Si ya hay una
    transacción activa —p. ej. la aplicación sanitaria tomó el bloqueo antes de crear su baja—
    reutiliza esa conexión sin volver a bloquear (la baja queda dentro de la misma transacción atómica).
    """
    with _applock_transaction(_RECURSO_SANIDAD, "Otra baja de stock está en curso. Volvé a intentar."):
        yield


@contextmanager
def _applock_transaction(recurso, mensaje_ocupado: str, timeout_ms: int = 10000):
    """Toma uno o más `sp_getapplock` exclusivos en una sola transacción.

    `recurso` puede ser un nombre (str) o una secuencia de nombres; en el segundo caso se adquieren en el
    orden dado dentro de la misma transacción (un bloqueo compuesto). Mantener un orden global consistente
    entre llamantes evita interbloqueos.
    """
    recursos = (recurso,) if isinstance(recurso, str) else tuple(recurso)
    _assert_target_is_wc()
    if _reconciliation_connection.get() is not None:
        yield
        return
    # `autocommit=True` + `BEGIN/COMMIT/ROLLBACK TRANSACTION` explícitos por
    # SQL, en vez de `autocommit=False` + `conn.commit()`/`conn.rollback()`
    # de pyodbc: bug real encontrado 2026-09-29 corriendo la conciliación
    # masiva, reproducido 30/30 veces — con `autocommit=False`, una conexión
    # reciclada del *connection pooling* del driver ODBC (fuera del control
    # de `pyodbc.pooling`) deja @@TRANCOUNT en un estado inconsistente según
    # si la conexión es nueva o reciclada (a veces 0, a veces ya 1 antes de
    # que corra la primera sentencia propia), así que ni un `BEGIN
    # TRANSACTION` incondicional ni uno condicionado a `@@TRANCOUNT=0`
    # evitan de forma confiable la doble anidación (`sp_getapplock`/inserts
    # que devolvían éxito con un id válido y no persistían nada). Con
    # `autocommit=True` pyodbc nunca abre una transacción implícita por su
    # cuenta — el `BEGIN TRANSACTION` explícito es siempre el único, sin
    # importar si la conexión es nueva o reciclada (confirmado 30/30).
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=True, readonly=False)
    token = None
    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN TRANSACTION")
        for recurso_actual in recursos:
            cursor.execute(
                "SET NOCOUNT ON; DECLARE @r int; EXEC @r = sys.sp_getapplock "
                "@Resource=?, @LockMode='Exclusive', @LockOwner='Transaction', "
                "@LockTimeout=?; SELECT @r",
                (recurso_actual, timeout_ms),
            )
            while cursor.description is None:
                if not cursor.nextset():
                    raise RuntimeError("El bloqueo no devolvió resultado.")
            if cursor.fetchone()[0] < 0:
                raise ValueError(mensaje_ocupado)
        token = _reconciliation_connection.set(conn)
        yield
        cursor.execute("COMMIT TRANSACTION")
    except Exception:
        conn.cursor().execute("IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION")
        raise
    finally:
        if token is not None:
            _reconciliation_connection.reset(token)
        conn.close()


def atomic_reconciliation(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        with reconciliation_transaction():
            return fn(*args, **kwargs)

    return wrapped


_DEVELOPMENT_DATABASE = "WC"

_FORBIDDEN_KEYWORDS = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "MERGE",
    "TRUNCATE",
    "ALTER",
    "DROP",
    "EXEC",
    "EXECUTE",
)

# `SELECT ... INTO new_table` creates a table — a write disguised as a
# SELECT. `\bINTO\b` alone would also match legitimate `INSERT INTO`, but
# that's already rejected by the INSERT keyword check above, so any
# remaining bare INTO is the SELECT INTO form.
_SELECT_INTO_RE = re.compile(r"\bINTO\b")

# Match forbidden keywords only as whole words. A plain substring test flags
# legitimate column/alias names that happen to contain a keyword (e.g.
# `FuenteAlternativa`/`SubcategoriaAlternativa` contain "ALTER"), yet never
# relaxes the real guard: `ALTER TABLE`, `UPDATE x`, etc. still match because
# the keyword stands as its own word (bug found 2026-11-27, hallazgo TEC-013).
_FORBIDDEN_RE = re.compile(r"\b(?:" + "|".join(_FORBIDDEN_KEYWORDS) + r")\b")


def _assert_read_only(sql: str) -> None:
    """Defensive guard: refuse to run anything that isn't a SELECT.

    This is a last line of defense, not a substitute for writing only
    SELECT statements in repository code. The real enforcement is the
    read-only role of the SQL Server login behind this DSN.
    """
    normalized = sql.strip().upper()
    if not normalized.startswith("SELECT") and not normalized.startswith("WITH"):
        raise ValueError("Only SELECT statements are allowed through this connection")
    forbidden = _FORBIDDEN_RE.search(normalized)
    if forbidden:
        raise ValueError(f"Forbidden keyword '{forbidden.group(0)}' detected in query")
    if _SELECT_INTO_RE.search(normalized):
        raise ValueError("SELECT INTO is not allowed through this connection")
    if ";" in sql.strip().rstrip(";"):
        raise ValueError("Multiple statements are not allowed through this connection")


def _coerce_params(params: tuple) -> tuple:
    """Convert plain `date` params to `datetime` before binding.

    pyodbc raises 'HYC00 SQLBindParameter' when binding a `datetime.date`
    against this schema's `datetime` columns (every date/time column here
    is `datetime`, confirmed against INFORMATION_SCHEMA) — see
    src/db/params.py for the original discovery. Centralized here so no
    caller can forget the conversion.
    """
    return tuple(as_sql_datetime(p) if isinstance(p, date) else p for p in params)


def _assert_target_is_wc() -> None:
    """Hard stop: application connections must target `WC`, the production
    database since the 2026-09-25 cutover (name kept for historical
    continuity — it no longer means "working copy").

    Checking only that the configured database is not `LaHerencia` leaves
    typos and unexpected database names writable. Restricting the target to
    the explicitly designated database protects `LaHerencia` (frozen) and
    prevents writes to any other database by mistake.
    """
    if DATABASE.strip().lower() != _DEVELOPMENT_DATABASE.lower():
        raise RuntimeError(
            "Refusing database access: LA_HERENCIA_DATABASE is set to "
            f"'{DATABASE}', but development must use '{_DEVELOPMENT_DATABASE}'."
        )


@contextmanager
def get_connection(*, readonly: bool = True) -> Generator[pyodbc.Connection, None, None]:
    """Yield a new, independent pyodbc connection.

    Each request opens and closes its own connection (no shared server-side
    session state), so concurrent reads from multiple users never block one
    another (FR-014).
    """
    _assert_target_is_wc()
    active = _reconciliation_connection.get()
    if active is not None:
        yield active
        return
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=True, readonly=readonly)
    try:
        yield conn
    finally:
        conn.close()


def _coerce_row(row_dict: dict) -> dict:
    """`money`/`decimal` llegan de pyodbc como `Decimal`. Los endpoints que
    devuelven estas filas directamente (sin pasar por un schema Pydantic)
    no los convierten solos: FastAPI los serializa como *string* en el JSON
    ("5000934.0000"), y el frontend, que espera number, termina concatenando
    texto en vez de sumar (bug real de UI, 2026-09-24). Un solo punto de
    conversión acá cubre todos los endpoints, no solo los que usan
    response_model."""
    return {k: float(v) if isinstance(v, Decimal) else v for k, v in row_dict.items()}


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    """Run a parameterized SELECT and return rows as a list of dicts."""
    _assert_read_only(sql)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, _coerce_params(params))
        columns = [column[0] for column in cursor.description]
        return [_coerce_row(dict(zip(columns, row, strict=True))) for row in cursor.fetchall()]


def fetch_one(sql: str, params: tuple = ()) -> dict | None:
    """Run a parameterized SELECT and return the first row as a dict, or None."""
    _assert_read_only(sql)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, _coerce_params(params))
        columns = [column[0] for column in cursor.description]
        row = cursor.fetchone()
        if row is None:
            return None
        return _coerce_row(dict(zip(columns, row, strict=True)))


def execute_write(sql: str, params: tuple = ()) -> int:
    """Run a single parameterized INSERT/UPDATE/DELETE against `WC` only.

    Refuses outright (`_assert_target_is_wc`) if this process is somehow
    configured to point at `LaHerencia` — the golden rule (2026-09-17):
    only `WC` may ever be written to. Returns the affected row count.
    """
    _assert_target_is_wc()
    normalized = sql.strip().upper()
    if not any(normalized.startswith(verb) for verb in ("INSERT", "UPDATE", "DELETE")):
        raise ValueError("execute_write only accepts INSERT/UPDATE/DELETE statements")
    if any(kw in normalized for kw in ("DROP", "TRUNCATE", "ALTER", "EXEC", "EXECUTE")):
        raise ValueError("Forbidden keyword detected in write statement")
    if ";" in sql.strip().rstrip(";"):
        raise ValueError("Multiple statements are not allowed through this connection")

    with get_connection(readonly=False) as conn:
        cursor = conn.cursor()
        cursor.execute(sql, _coerce_params(params))
        return cursor.rowcount


def execute_insert_returning_id(sql: str, params: tuple = ()) -> int:
    """Run an INSERT with an `OUTPUT INSERTED.<col>` clause against `WC`.

    Same guards as `execute_write`, but returns the single scalar value
    produced by the OUTPUT clause (e.g. the new identity id) instead of
    the affected row count.
    """
    _assert_target_is_wc()
    normalized = sql.strip().upper()
    if not normalized.startswith("INSERT"):
        raise ValueError("execute_insert_returning_id only accepts INSERT statements")
    if "OUTPUT" not in normalized:
        raise ValueError("execute_insert_returning_id requires an OUTPUT clause")
    if any(kw in normalized for kw in ("DROP", "TRUNCATE", "ALTER", "EXEC", "EXECUTE")):
        raise ValueError("Forbidden keyword detected in write statement")
    if ";" in sql.strip().rstrip(";"):
        raise ValueError("Multiple statements are not allowed through this connection")

    with get_connection(readonly=False) as conn:
        cursor = conn.cursor()
        cursor.execute(sql, _coerce_params(params))
        row = cursor.fetchone()
        return row[0]


def _validate_write_statement(sql: str) -> str:
    """Shared guard for a single statement inside a transaction (see `execute_write`)."""
    normalized = sql.strip().upper()
    if not any(normalized.startswith(verb) for verb in ("INSERT", "UPDATE", "DELETE")):
        raise ValueError("execute_write_transaction only accepts INSERT/UPDATE/DELETE statements")
    if any(kw in normalized for kw in ("DROP", "TRUNCATE", "ALTER", "EXEC", "EXECUTE")):
        raise ValueError("Forbidden keyword detected in write statement")
    if ";" in sql.strip().rstrip(";"):
        raise ValueError("Multiple statements are not allowed through this connection")
    return normalized


def execute_write_transaction(statements: list) -> list:
    """Run several parameterized INSERT/UPDATE/DELETE statements as one transaction against `WC`.

    All-or-nothing: opens a single connection with `autocommit=False`,
    executes every statement in order, commits only if all succeed, and
    rolls back the whole batch on any failure — needed because a Compra's
    cabecera/líneas/vencimientos have no real foreign keys in SQL Server
    (confirmed via `sys.foreign_keys`), so a partial write would leave an
    orphaned, inconsistent Compra (see research.md §1).

    Each item in `statements` is either a static `(sql, params)` tuple, or
    a callable `(results_so_far: list) -> (sql, params)` for statements
    that need a value produced by an earlier statement in the same
    transaction (e.g. the `IdCompra` from an `OUTPUT INSERTED.IdDeuda`
    insert, needed by the line/vencimiento inserts that follow it) —
    building that dependent SQL ahead of time, before the id exists, is
    not possible with a plain list of tuples.

    Each resolved statement is validated exactly like `execute_write`
    (only INSERT/UPDATE/DELETE, no DDL, no multi-statement strings). A
    statement with an `OUTPUT` clause returns its scalar value (like
    `execute_insert_returning_id`); otherwise the statement's rowcount is
    returned. Returns a list with one entry per input statement, in order.
    """
    _assert_target_is_wc()
    if not statements:
        raise ValueError("execute_write_transaction requires at least one statement")

    # Validate every statement we can check without executing anything yet
    # (static tuples) before opening a connection, same as `execute_write`.
    for item in statements:
        if not callable(item):
            _validate_write_statement(item[0])

    active = _reconciliation_connection.get()
    # `autocommit=True` + `BEGIN/COMMIT/ROLLBACK TRANSACTION` explícitos: ver
    # el comentario completo en `reconciliation_transaction` — con
    # `autocommit=False` una conexión reciclada del connection pooling del
    # driver ODBC deja @@TRANCOUNT en un estado inconsistente y ni siquiera
    # `IF @@TRANCOUNT = 0 BEGIN TRANSACTION` evita de forma confiable que
    # cada INSERT/UPDATE quede autocommiteado statement por statement (bug
    # real, reproducido 2026-09-29 corriendo la conciliación masiva).
    conn = active or pyodbc.connect(CONNECTION_STRING, autocommit=True, readonly=False)
    try:
        cursor = conn.cursor()
        if active is None:
            cursor.execute("BEGIN TRANSACTION")
        results: list = []
        for item in statements:
            sql, params = item(results) if callable(item) else item
            normalized = _validate_write_statement(sql)
            cursor.execute(sql, _coerce_params(params))
            if "OUTPUT" in normalized:
                results.append(cursor.fetchone()[0])
            else:
                results.append(cursor.rowcount)
        if active is None:
            cursor.execute("COMMIT TRANSACTION")
        return results
    except Exception:
        if active is None:
            conn.cursor().execute("IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION")
        raise
    finally:
        if active is None:
            conn.close()
