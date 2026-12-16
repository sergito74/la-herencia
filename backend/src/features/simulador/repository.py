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
    return fetch_all("SELECT Clave clave, Ambito ambito, Campania campania, Valor valor, ValorHistorico historico, ValorTexto texto, "
                     "Modificado modificado FROM dbo.SimParametro WHERE IdEscenario=?", (id_,))


def guardar_cambios(id_: int, filas: list[dict]) -> None:
    with _cn() as cn:
        for f in filas:
            cn.execute('DELETE FROM dbo.SimParametro WHERE IdEscenario=? AND Clave=? AND Ambito=? AND Campania=? AND Periodo=?',
                       (id_, f['clave'], f['ambito'], f['campania'], ''))
            if f.get('restaurar'):
                continue
            cn.execute("INSERT INTO dbo.SimParametro (IdEscenario, Clave, Ambito, Campania, Periodo, Valor, ValorHistorico, ValorTexto, "
                       "Unidad, Origen) VALUES (?,?,?,?,'',?,?,?,?,'usuario')",
                       (id_, f['clave'], f['ambito'], f['campania'], f['valor'], f.get('historico'), f.get('texto'), f['unidad']))
        cn.commit()


def _json(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError(type(o))


def guardar_simulacion(id_escenario: int, hoy: date, r: dict, parametros: list[dict], saldo: dict, resumen: list[dict],
                       backtest: dict | None = None) -> int:
    detalle = gzip.compress(json.dumps({'lineas': r['lineas'], 'periodos': r['periodos'], 'real': r.get('real', []),
                                        'rodeo': r.get('rodeo', []), 'banda': r.get('banda'), 'backtest': backtest},
                                       default=_json).encode())
    q, m = r['quiebre'], r['minimo']
    with _cn() as cn:
        cur = cn.execute(
            'INSERT INTO dbo.SimCorrida (IdEscenario, FechaCorte, ParametrosJSON, FechaSaldoInicial, SaldoInicialARS, SaldoInicialUSD, '
            'SaldoMinimoUSD, SaldoMinimoARS, ColchonUSD, FechaPrimerQuiebre, FaltanteQuiebreUSD, FaltanteQuiebreARS, DetalleGz, EsBacktest) '
            'OUTPUT INSERTED.IdCorrida VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (id_escenario, hoy.isoformat(), json.dumps(parametros, default=_json), str(saldo['fechaExtracto'] or hoy)[:10],
             saldo['total'], r['saldoInicialUsd'], m['saldoUsd'], m['saldoArs'], r['colchonUsd'],
             str(q['hasta'])[:10] if q else None, q['faltanteUsd'] if q else None, q['faltanteArs'] if q else None,
             pyodbc.Binary(detalle), 1 if backtest else 0))
        id_ = cur.fetchone()[0]
        cur.fast_executemany = True
        if resumen:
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


# ---- Líneas de crédito (reales, comunes a todos los escenarios) y palancas aplicadas en un escenario ----

TIPOS_LINEA = {'canje': 'Canje', 'tarjeta_agro': 'Tarjeta agro', 'echeq_descuento': 'Descuento de eCheq', 'prestamo': 'Préstamo'}

_SQL_LINEAS = """SELECT IdLinea id, Tipo tipo, Entidad entidad, Moneda moneda,
        CAST(CASE WHEN Moneda='USD' THEN TopeUSD ELSE TopeARS END AS float) tope,
        CAST(ISNULL(CASE WHEN Moneda='USD' THEN UsadoUSD ELSE UsadoARS END, 0) AS float) usado,
        CAST(TasaAnual AS float) tasaAnual, PlazoDias plazoDias, VigenciaHasta vigenciaHasta,
        CAST(RecargoContadoPct AS float) recargoPct, CAST(ComisionPct AS float) comisionPct, Amortizacion amortizacion
    FROM dbo.SimLineaCredito WHERE Vigente=1"""


def lineas() -> list[dict]:
    return fetch_all(_SQL_LINEAS + ' ORDER BY Entidad, Tipo')


def linea(id_: int) -> dict:
    l = fetch_one(_SQL_LINEAS + ' AND IdLinea=?', (id_,))
    if not l:
        raise ErrorUsuario('La línea de crédito no existe')
    return l


def guardar_linea(d: dict, id_: int | None = None) -> int:
    if d['tipo'] not in TIPOS_LINEA:
        raise ErrorUsuario('Tipo de línea desconocido')
    if d['moneda'] not in ('ARS', 'USD'):
        raise ErrorUsuario('La moneda tiene que ser pesos o dólares')
    if (d.get('amortizacion') or 'vencimiento') not in ('vencimiento', 'frances', 'aleman'):
        raise ErrorUsuario('Sistema de amortización desconocido')
    if (d.get('recargoPct') or 0) < 0 or not 0 <= (d.get('comisionPct') or 0) < 100:
        raise ErrorUsuario('El recargo y la comisión no pueden ser negativos, y la comisión tiene que ser menor que 100 %')
    if d['tope'] <= 0 or d['plazoDias'] <= 0 or d['tasaAnual'] < 0 or (d.get('usado') or 0) < 0:
        raise ErrorUsuario('El tope y el plazo tienen que ser mayores que cero, y la tasa y lo usado no pueden ser negativos')
    usd = d['moneda'] == 'USD'
    vals = (d['tipo'], d['entidad'].strip(), d['moneda'], None if usd else d['tope'], d['tope'] if usd else None,
            None if usd else (d.get('usado') or 0), (d.get('usado') or 0) if usd else None, d['tasaAnual'], d['plazoDias'],
            d.get('vigenciaHasta'), d.get('recargoPct') or 0, d.get('comisionPct') or 0, d.get('amortizacion') or 'vencimiento')
    with _cn() as cn:
        if id_:
            linea(id_)
            cn.execute('UPDATE dbo.SimLineaCredito SET Tipo=?, Entidad=?, Moneda=?, TopeARS=?, TopeUSD=?, UsadoARS=?, UsadoUSD=?, '
                       'TasaAnual=?, PlazoDias=?, VigenciaHasta=?, RecargoContadoPct=?, ComisionPct=?, Amortizacion=? WHERE IdLinea=?', (*vals, id_))
        else:
            id_ = cn.execute('INSERT INTO dbo.SimLineaCredito (Tipo, Entidad, Moneda, TopeARS, TopeUSD, UsadoARS, UsadoUSD, TasaAnual, '
                             'PlazoDias, VigenciaHasta, RecargoContadoPct, ComisionPct, Amortizacion) OUTPUT INSERTED.IdLinea '
                             'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', vals).fetchone()[0]
        cn.commit()
    return int(id_)


def baja_linea(id_: int) -> None:
    linea(id_)
    with _cn() as cn:
        cn.execute('UPDATE dbo.SimLineaCredito SET Vigente=0 WHERE IdLinea=?', (id_,))
        cn.commit()


def palancas(ids_escenarios: list[int]) -> list[dict]:
    """Palancas aplicadas en estos escenarios (el escenario y los de arriba: se heredan como los parámetros)."""
    if not ids_escenarios:
        return []
    marcas = ','.join('?' * len(ids_escenarios))
    filas = fetch_all(f"SELECT IdEvento id, IdEscenario escenario, Fecha fecha, CAST(ImporteUSD AS float) montoUsd, Detalle detalle "
                      f"FROM dbo.SimEvento WHERE Tipo='palanca' AND IdEscenario IN ({marcas}) ORDER BY Fecha, IdEvento",
                      tuple(ids_escenarios))
    for f in filas:
        f.update(json.loads(f.pop('detalle') or '{}'))
        if isinstance(f['fecha'], str):
            f['fecha'] = date.fromisoformat(f['fecha'][:10])
    return filas


def aplicar_palanca(id_escenario: int, fecha: date, monto_usd: float, detalle: dict) -> int:
    with _cn() as cn:
        id_ = cn.execute("INSERT INTO dbo.SimEvento (IdEscenario, Tipo, Fecha, ImporteUSD, Detalle) OUTPUT INSERTED.IdEvento "
                         "VALUES (?, 'palanca', ?, ?, ?)", (id_escenario, fecha, monto_usd, json.dumps(detalle, ensure_ascii=False))
                         ).fetchone()[0]
        cn.commit()
    return int(id_)


def quitar_palanca(id_escenario: int, id_evento: int) -> None:
    if not fetch_one("SELECT 1 x FROM dbo.SimEvento WHERE IdEvento=? AND IdEscenario=? AND Tipo='palanca'", (id_evento, id_escenario)):
        raise ErrorUsuario('Esa palanca no es de este escenario')
    with _cn() as cn:
        cn.execute('DELETE FROM dbo.SimEvento WHERE IdEvento=?', (id_evento,))
        cn.commit()


RIESGO = ('granizo', 'sequia', 'inundacion')


# ---- Riesgo: eventos (granizo, sequía, inundación) y pólizas de granizo, por escenario (se heredan) ----

def eventos_riesgo(ids_escenarios: list[int], tipos: tuple = RIESGO) -> list[dict]:
    if not ids_escenarios:
        return []
    marcas = ','.join('?' * len(ids_escenarios))
    filas = fetch_all(f"SELECT IdEvento id, IdEscenario escenario, Tipo tipo, RTRIM(Campania) campania, Fecha fecha, Ambito ambito, "
                      f"CAST(Porcentaje AS float) porcentaje, Detalle detalle FROM dbo.SimEvento "
                      f"WHERE Tipo IN ({','.join('?' * len(tipos))}) AND IdEscenario IN ({marcas}) ORDER BY Campania, Fecha, IdEvento",
                      (*tipos, *ids_escenarios))
    for f in filas:
        f['detalle'] = json.loads(f['detalle'] or '{}')
        if isinstance(f['fecha'], str):
            f['fecha'] = date.fromisoformat(f['fecha'][:10])
        elif isinstance(f['fecha'], datetime):
            f['fecha'] = f['fecha'].date()
    return filas


def guardar_evento(id_escenario: int, d: dict, id_evento: int | None = None, tipos: tuple = RIESGO) -> int:
    vals = (d['tipo'], d['campania'], d.get('fecha'), d.get('ambito') or '', d['porcentaje'],
            json.dumps(d.get('detalle') or {}, ensure_ascii=False))
    with _cn() as cn:
        if id_evento:
            n = cn.execute("UPDATE dbo.SimEvento SET Tipo=?, Campania=?, Fecha=?, Ambito=?, Porcentaje=?, Detalle=? "
                           f"WHERE IdEvento=? AND IdEscenario=? AND Tipo IN ({','.join('?' * len(tipos))})",
                           (*vals, id_evento, id_escenario, *tipos)).rowcount
            if not n:
                raise ErrorUsuario('Ese evento no es de este escenario')
        else:
            id_evento = cn.execute('INSERT INTO dbo.SimEvento (Tipo, Campania, Fecha, Ambito, Porcentaje, Detalle, IdEscenario) '
                                   'OUTPUT INSERTED.IdEvento VALUES (?,?,?,?,?,?,?)', (*vals, id_escenario)).fetchone()[0]
        cn.commit()
    return int(id_evento)


def quitar_evento(id_escenario: int, id_evento: int, tipos: tuple = RIESGO) -> None:
    with _cn() as cn:
        n = cn.execute(f"DELETE FROM dbo.SimEvento WHERE IdEvento=? AND IdEscenario=? AND Tipo IN ({','.join('?' * len(tipos))})",
                       (id_evento, id_escenario, *tipos)).rowcount
        if not n:
            raise ErrorUsuario('Ese evento no es de este escenario')
        cn.commit()


def polizas(ids_escenarios: list[int]) -> list[dict]:
    if not ids_escenarios:
        return []
    marcas = ','.join('?' * len(ids_escenarios))
    filas = fetch_all(f"SELECT IdPoliza id, IdEscenario escenario, RTRIM(Campania) campania, Cultivo cultivo, Lotes lotes, "
                      f"CAST(SumaHaUSD AS float) sumaHaUsd, CAST(TasaPct AS float) tasaPct, CAST(FranquiciaPct AS float) franquiciaPct, "
                      f"FormaPago formaPago, FechaPago fechaPago, DiasIndemnizacion dias, TipoFranquicia tipoFranquicia, "
                      f"InicioCobertura inicioCobertura, CAST(RecargoPct AS float) recargoPct, CAST(CanjeTHa AS float) canjeTHa FROM dbo.SimPoliza "
                      f"WHERE IdEscenario IN ({marcas}) ORDER BY Campania, Cultivo", tuple(ids_escenarios))
    for f in filas:
        for k in ('fechaPago', 'inicioCobertura'):
            if isinstance(f[k], str):
                f[k] = date.fromisoformat(f[k][:10])
            elif isinstance(f[k], datetime):
                f[k] = f[k].date()
    return filas


def guardar_poliza(id_escenario: int, d: dict, id_poliza: int | None = None) -> int:
    vals = (d['campania'], d['cultivo'], d.get('lotes') or '', d.get('sumaHaUsd'), d['tasaPct'], d.get('franquiciaPct') or 0,
            d['formaPago'], d.get('fechaPago'), d.get('dias') or 45, d.get('tipoFranquicia') or 'deducible', d.get('inicioCobertura'),
            d.get('recargoPct') or 0, d.get('canjeTHa'))
    if vals[9] not in ('deducible', 'no_deducible'):
        raise ErrorUsuario('Tipo de franquicia desconocido')
    if vals[11] < 0 or (vals[12] is not None and vals[12] < 0):
        raise ErrorUsuario('El recargo y las toneladas del canje no pueden ser negativos')
    with _cn() as cn:
        if id_poliza:
            n = cn.execute('UPDATE dbo.SimPoliza SET Campania=?, Cultivo=?, Lotes=?, SumaHaUSD=?, TasaPct=?, FranquiciaPct=?, FormaPago=?, '
                           'FechaPago=?, DiasIndemnizacion=?, TipoFranquicia=?, InicioCobertura=?, RecargoPct=?, CanjeTHa=? '
                           'WHERE IdPoliza=? AND IdEscenario=?', (*vals, id_poliza, id_escenario)).rowcount
            if not n:
                raise ErrorUsuario('Esa póliza no es de este escenario')
        else:
            id_poliza = cn.execute('INSERT INTO dbo.SimPoliza (Campania, Cultivo, Lotes, SumaHaUSD, TasaPct, FranquiciaPct, FormaPago, '
                                   'FechaPago, DiasIndemnizacion, TipoFranquicia, InicioCobertura, RecargoPct, CanjeTHa, IdEscenario) '
                                   'OUTPUT INSERTED.IdPoliza VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                   (*vals, id_escenario)).fetchone()[0]
        cn.commit()
    return int(id_poliza)


def quitar_poliza(id_escenario: int, id_poliza: int) -> None:
    with _cn() as cn:
        n = cn.execute('DELETE FROM dbo.SimPoliza WHERE IdPoliza=? AND IdEscenario=?', (id_poliza, id_escenario)).rowcount
        if not n:
            raise ErrorUsuario('Esa póliza no es de este escenario')
        cn.commit()


def simulaciones(id_escenario: int) -> list[dict]:
    return fetch_all('SELECT IdCorrida id, Ejecutada ejecutada, FechaCorte fechaCorte, CAST(SaldoMinimoUSD AS float) saldoMinimoUsd '
                     'FROM dbo.SimCorrida WHERE IdEscenario=? AND EsBacktest=0 ORDER BY Ejecutada DESC, IdCorrida DESC', (id_escenario,))


def ultimo_backtest() -> dict | None:
    f = fetch_one('SELECT TOP 1 IdCorrida id FROM dbo.SimCorrida WHERE EsBacktest=1 ORDER BY Ejecutada DESC, IdCorrida DESC')
    return simulacion(f['id']) if f else None
