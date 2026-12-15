"""Tablas Sim*: escenarios, parámetros cambiados por Sergio y simulaciones guardadas (congeladas).

En SimParametro solo se guardan los valores que Sergio cambió (Origen='usuario'); los históricos se recalculan al abrir
(el Base se actualiza solo, FR-028) y "Volver al histórico" borra el cambio.
"""

from __future__ import annotations

import gzip
import json
from datetime import date, datetime

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc, fetch_all, fetch_one


class ErrorUsuario(ValueError):
    """Error con un mensaje pensado para mostrarse tal cual en pantalla."""


def _cn():
    _assert_target_is_wc()
    return pyodbc.connect(CONNECTION_STRING, autocommit=False)


def base(campania_inicio: str) -> dict:
    """El escenario Base; se crea vacío la primera vez (sus valores salen del histórico)."""
    e = fetch_one('SELECT IdEscenario id, Nombre nombre, Campanias campanias FROM dbo.SimEscenario WHERE EsBase=1 AND Activo=1')
    if e:
        return e
    with _cn() as cn:
        cn.execute("INSERT INTO dbo.SimEscenario (Nombre, EsBase, CampaniaInicio, Campanias) VALUES ('Base', 1, ?, 5)",
                   (campania_inicio,))
        cn.commit()
    return fetch_one('SELECT IdEscenario id, Nombre nombre, Campanias campanias FROM dbo.SimEscenario WHERE EsBase=1 AND Activo=1')


def escenario(id_: int) -> dict:
    e = fetch_one('SELECT IdEscenario id, Nombre nombre, IdEscenarioPadre padre, EsBase esBase, Campanias campanias '
                  'FROM dbo.SimEscenario WHERE IdEscenario=? AND Activo=1', (id_,))
    if not e:
        raise LookupError('El escenario no existe')
    return e


def cambios(id_: int) -> list[dict]:
    return fetch_all("SELECT Clave clave, Ambito ambito, Campania campania, Valor valor, ValorHistorico historico, Modificado modificado "
                     "FROM dbo.SimParametro WHERE IdEscenario=?", (id_,))


def guardar_cambios(id_: int, filas: list[dict]) -> None:
    with _cn() as cn:
        for f in filas:
            cn.execute('DELETE FROM dbo.SimParametro WHERE IdEscenario=? AND Clave=? AND Ambito=? AND Campania=? AND Periodo=?',
                       (id_, f['clave'], f['ambito'], f['campania'], ''))
            if f.get('restaurar'):
                continue
            cn.execute("INSERT INTO dbo.SimParametro (IdEscenario, Clave, Ambito, Campania, Periodo, Valor, ValorHistorico, Unidad, "
                       "Origen) VALUES (?,?,?,?,'',?,?,?,'usuario')",
                       (id_, f['clave'], f['ambito'], f['campania'], f['valor'], f.get('historico'), f['unidad']))
        cn.commit()


def _json(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError(type(o))


def guardar_simulacion(id_escenario: int, hoy: date, r: dict, parametros: list[dict], saldo: dict, resumen: list[dict]) -> int:
    detalle = gzip.compress(json.dumps({'lineas': r['lineas'], 'periodos': r['periodos'], 'real': r.get('real', []),
                                        'rodeo': r.get('rodeo', [])},
                                       default=_json).encode())
    q, m = r['quiebre'], r['minimo']
    with _cn() as cn:
        cur = cn.execute(
            'INSERT INTO dbo.SimCorrida (IdEscenario, FechaCorte, ParametrosJSON, FechaSaldoInicial, SaldoInicialARS, SaldoInicialUSD, '
            'SaldoMinimoUSD, SaldoMinimoARS, ColchonUSD, FechaPrimerQuiebre, FaltanteQuiebreUSD, FaltanteQuiebreARS, DetalleGz) '
            'OUTPUT INSERTED.IdCorrida VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (id_escenario, hoy.isoformat(), json.dumps(parametros, default=_json), str(saldo['fechaExtracto'] or hoy)[:10],
             saldo['total'], r['saldoInicialUsd'], m['saldoUsd'], m['saldoArs'], r['colchonUsd'],
             str(q['hasta'])[:10] if q else None, q['faltanteUsd'] if q else None, q['faltanteArs'] if q else None,
             pyodbc.Binary(detalle)))
        id_ = cur.fetchone()[0]
        cur.fast_executemany = True
        cur.executemany('INSERT INTO dbo.SimCorridaResumen (IdCorrida, Periodo, Actividad, Rubro, Capa, IngresoUSD, EgresoUSD, SaldoUSD) '
                        'VALUES (?,?,?,?,?,?,?,?)',
                        [(id_, x['periodo'], x['actividad'], x['rubro'][:80], x['capa'], x['ingreso'], x['egreso'], x.get('saldo'))
                         for x in resumen])
        cn.commit()
    return int(id_)


def ultima_simulacion(id_escenario: int) -> dict | None:
    return fetch_one('SELECT TOP 1 IdCorrida id, Ejecutada ejecutada, FechaCorte fechaCorte FROM dbo.SimCorrida '
                     'WHERE IdEscenario=? AND EsBacktest=0 ORDER BY Ejecutada DESC, IdCorrida DESC', (id_escenario,))


def simulacion(id_: int) -> dict:
    with _cn() as cn:
        f = cn.execute('SELECT IdCorrida, IdEscenario, Ejecutada, FechaCorte, FechaSaldoInicial, SaldoInicialARS, SaldoInicialUSD, '
                       'SaldoMinimoUSD, SaldoMinimoARS, ColchonUSD, FechaPrimerQuiebre, FaltanteQuiebreUSD, FaltanteQuiebreARS, '
                       'DetalleGz, ParametrosJSON FROM dbo.SimCorrida WHERE IdCorrida=?', (id_,)).fetchone()
    if not f:
        raise LookupError('La simulación no existe')
    d = json.loads(gzip.decompress(f.DetalleGz).decode())
    return {'id': f.IdCorrida, 'idEscenario': f.IdEscenario, 'ejecutada': f.Ejecutada, 'fechaCorte': f.FechaCorte,
            'fechaSaldoInicial': f.FechaSaldoInicial, 'saldoInicialArs': float(f.SaldoInicialARS),
            'saldoInicialUsd': float(f.SaldoInicialUSD), 'saldoMinimoUsd': float(f.SaldoMinimoUSD),
            'saldoMinimoArs': float(f.SaldoMinimoARS), 'colchonUsd': float(f.ColchonUSD),
            'fechaPrimerQuiebre': f.FechaPrimerQuiebre,
            'faltanteUsd': float(f.FaltanteQuiebreUSD) if f.FaltanteQuiebreUSD is not None else None,
            'faltanteArs': float(f.FaltanteQuiebreARS) if f.FaltanteQuiebreARS is not None else None,
            'parametros': json.loads(f.ParametrosJSON), **d}


def escenarios() -> list[dict]:
    """Escenarios activos con su última simulación (saldo mínimo y primer quiebre)."""
    return fetch_all("""
        SELECT e.IdEscenario id, e.Nombre nombre, e.Descripcion descripcion, e.EsBase esBase, e.IdEscenarioPadre padre,
               p.Nombre nombrePadre, s.IdCorrida idSimulacion, s.Ejecutada ejecutada, s.SaldoMinimoUSD saldoMinimoUsd,
               s.SaldoMinimoARS saldoMinimoArs, s.FechaPrimerQuiebre fechaPrimerQuiebre, s.FaltanteQuiebreARS faltanteArs,
               (SELECT COUNT(*) FROM dbo.SimParametro x WHERE x.IdEscenario=e.IdEscenario) cambios
        FROM dbo.SimEscenario e
        LEFT JOIN dbo.SimEscenario p ON p.IdEscenario=e.IdEscenarioPadre
        OUTER APPLY (SELECT TOP 1 * FROM dbo.SimCorrida c WHERE c.IdEscenario=e.IdEscenario AND c.EsBacktest=0
                     ORDER BY c.Ejecutada DESC, c.IdCorrida DESC) s
        WHERE e.Activo=1 ORDER BY e.EsBase DESC, e.Nombre""")


def crear_escenario(nombre: str, id_padre: int, descripcion: str | None) -> int:
    padre = escenario(id_padre)
    if fetch_one('SELECT 1 x FROM dbo.SimEscenario WHERE Activo=1 AND Nombre=?', (nombre,)):
        raise ErrorUsuario('Ya hay un escenario con ese nombre')
    with _cn() as cn:
        id_ = cn.execute("INSERT INTO dbo.SimEscenario (Nombre, IdEscenarioPadre, EsBase, Descripcion, CampaniaInicio, Campanias) "
                         "OUTPUT INSERTED.IdEscenario SELECT ?, ?, 0, ?, CampaniaInicio, Campanias FROM dbo.SimEscenario "
                         "WHERE IdEscenario=?", (nombre, padre['id'], descripcion, padre['id'])).fetchone()[0]
        cn.commit()
    return int(id_)


def modificar_escenario(id_: int, nombre: str, descripcion: str | None) -> None:
    escenario(id_)
    if fetch_one('SELECT 1 x FROM dbo.SimEscenario WHERE Activo=1 AND Nombre=? AND IdEscenario<>?', (nombre, id_)):
        raise ErrorUsuario('Ya hay un escenario con ese nombre')
    with _cn() as cn:
        cn.execute('UPDATE dbo.SimEscenario SET Nombre=?, Descripcion=?, Modificado=SYSDATETIME() WHERE IdEscenario=?',
                   (nombre, descripcion, id_))
        cn.commit()


def baja_escenario(id_: int) -> None:
    e = escenario(id_)
    if e['esBase']:
        raise ErrorUsuario('El escenario Base no se puede dar de baja')
    if fetch_one('SELECT 1 x FROM dbo.SimEscenario WHERE Activo=1 AND IdEscenarioPadre=?', (id_,)):
        raise ErrorUsuario('Primero hay que dar de baja los escenarios que salen de este')
    with _cn() as cn:
        cn.execute('UPDATE dbo.SimEscenario SET Activo=0, Modificado=SYSDATETIME() WHERE IdEscenario=?', (id_,))
        cn.commit()
