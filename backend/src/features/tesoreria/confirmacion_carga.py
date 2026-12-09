"""Confirm a previously previewed BNA/Galicia Excel summary into `WC` (013).

Never trusts a client-side preview: every confirmation re-parses the
uploaded bytes with `excel_import.validar_y_previsualizar` (FR-002), so
what gets persisted is exactly what the file contains at confirmation
time, not a stale in-memory preview.

Duplicate detection (research.md §2) has no natural key shared between
the two banks' tables and their Excel exports — neither carries a source
system id — so it relies on fecha + importe (or débito/crédito) +
concepto/descripción normalizado + comprobante (when present), compared
only against the date range actually present in the uploaded file.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta

from src.db.connection import (
    bank_statement_import_transaction,
    execute_write_transaction,
    fetch_all,
    fetch_one,
)
from src.features.tesoreria import excel_import

_ESPACIOS_RE = re.compile(r"\s+")

BANCOS = ("bna", "galicia")


def _normalizar_concepto(texto: str | None) -> str:
    if not texto:
        return ""
    return _ESPACIOS_RE.sub(" ", texto).strip().upper()


def _norm_fecha(valor) -> date | None:
    """`fetch_all` returns SQL Server `datetime` columns as `datetime`, while
    the Excel preview produces plain `date` objects — comparing the two
    always evaluates to `False` in Python even for the same calendar day, so
    every real row would look "not a duplicate" no matter what. Normalize
    both sides to `date` before building the comparison key."""
    if valor is None:
        return None
    return valor.date() if hasattr(valor, "date") else valor


def _norm_monto(valor) -> float | None:
    """SQL Server `money` columns come back as `Decimal`; `Decimal == float`
    is always `False` in Python (never raises, just silently wrong), so
    every real amount also looked "different" from the Excel float. Cast
    both sides to `float` before comparing."""
    if valor is None:
        return None
    return round(float(valor), 2)


def _norm_comprobante(valor) -> str:
    """Both `Nro# Comprobante`/`Número de Comprobante` are `float` columns in
    SQL Server, so a real comprobante comes back as `999001.0`, while the
    Excel preview carries it as text (`"999001"`) — `str(999001.0) !=
    "999001"`, another silent mismatch. Normalize through `float` when the
    value is numeric so both sides compare equal."""
    if valor is None or valor == "":
        return ""
    try:
        return str(int(float(valor)))
    except (TypeError, ValueError):
        return str(valor).strip()


def _es_completa(banco: str, fila: dict) -> bool:
    if fila.get("fecha") is None:
        return False
    if banco == "bna":
        return fila.get("importe") is not None
    return fila.get("debitos") is not None or fila.get("creditos") is not None


def _rango_existentes(fechas: list[date]) -> tuple[datetime, datetime | None]:
    """TEC-006: [primer día 00:00, día siguiente al último 00:00).

    Con `BETWEEN desde AND hasta` un movimiento ya guardado con hora en el
    último día (p. ej. 15:20) quedaba afuera y se volvía a insertar. Para el
    31/12/9999 no existe medianoche siguiente: sin límite superior."""
    desde, hasta = min(fechas), max(fechas)
    inicio = datetime(desde.year, desde.month, desde.day)
    if hasta >= date.max:
        return inicio, None
    return inicio, datetime(hasta.year, hasta.month, hasta.day) + timedelta(days=1)


def _existentes_del_rango(banco: str, movimientos: list[dict]) -> list[dict]:
    """Movimientos ya guardados del mismo banco en el rango de fechas del archivo.

    TEC-007: trae además el formato (`Origen` de la carga que lo originó, `NULL`
    para filas históricas/manuales) y el saldo, que son las anclas del
    emparejamiento entre formatos (research.md §6)."""
    fechas = [_norm_fecha(m["fecha"]) for m in movimientos if m.get("fecha") is not None]
    if not fechas:
        return []
    inicio, fin = _rango_existentes(fechas)
    columna = "m.[Fecha / Hora Mov#]" if banco == "bna" else "m.Fecha"
    filtro = f"{columna} >= ?" + (f" AND {columna} < ?" if fin is not None else "")
    params = (inicio, fin) if fin is not None else (inicio,)
    if banco == "bna":
        sql = f"""
            SELECT m.[Fecha / Hora Mov#] AS fecha, m.Importe AS importe,
                   m.Concepto AS concepto, m.[Nro# Comprobante] AS comprobante,
                   m.IdCuentaBancaria AS idCuenta, CAST(NULL AS float) AS saldo,
                   c.Origen AS formato
            FROM dbo.[Movimientos BNA] m
            LEFT JOIN dbo.CargasResumenBancario_Movimientos v
                ON v.Banco = 'BNA' AND v.IdMovimiento = m.IdMovimientoBNA
            LEFT JOIN dbo.CargasResumenBancario c ON c.IdCarga = v.IdCarga
            WHERE {filtro}
        """
    else:
        sql = f"""
            SELECT m.Fecha AS fecha, m.[Débitos] AS debitos, m.[Créditos] AS creditos,
                   m.[Descripción] AS descripcion, m.[Número de Comprobante] AS numeroComprobante,
                   m.Saldo AS saldo, c.Origen AS formato
            FROM dbo.[Movimientos Galicia] m
            LEFT JOIN dbo.CargasResumenBancario_Movimientos v
                ON v.Banco = 'Galicia' AND v.IdMovimiento = m.IdMovimiento
            LEFT JOIN dbo.CargasResumenBancario c ON c.IdCarga = v.IdCarga
            WHERE {filtro}
        """
    return fetch_all(sql, params)


def _campos(banco: str, fila: dict) -> dict:
    """Campos normalizados para emparejar, comunes a Excel y PDF."""
    if banco == "bna":
        montos = (_norm_monto(fila.get("importe")),)
        texto = _normalizar_concepto(fila.get("concepto"))
        comprobante = _norm_comprobante(fila.get("comprobante"))
    else:
        # Débito/crédito vacío = 0: el PDF del Galicia trae None y la base guarda 0 (con None vs 0 el extracto de
        # noviembre 2026 se cargó dos veces, Excel 19/11 + PDF 04/12: 46 movimientos duplicados).
        montos = (_norm_monto(fila.get("debitos") or 0), _norm_monto(fila.get("creditos") or 0))
        texto = _normalizar_concepto(fila.get("descripcion"))
        comprobante = _norm_comprobante(fila.get("numeroComprobante"))
    return {
        "fecha": _norm_fecha(fila.get("fecha")),
        "montos": montos,
        "texto": texto,
        "comprobante": comprobante,
        "saldo": _norm_monto(fila.get("saldo")),
        "formato": fila.get("formato"),
        "idCuenta": fila.get("idCuenta"),
    }


_SIN_SALDO = "sin saldo utilizable ni comprobante común entre formatos"


def _fundamento(banco: str) -> str:
    banco_txt = "BNA sin saldo persistido" if banco == "bna" else "Galicia"
    return f"Importado sin coincidencia confirmable: {banco_txt} {_SIN_SALDO}."


def emparejar(
    banco: str, movimientos: list[dict], formato: str = "excel", cuenta: int | str | None = None
) -> list[dict]:
    """Resuelve cada fila entrante contra lo ya guardado (TEC-007, FR-014..FR-019).

    Devuelve, por fila, `{"estado": "omitido"|"insertado", "fundamento": str|None}`:

    - **Mismo formato** (p. ej. dos cargas de Excel): coincide por fecha +
      importe/(débito,crédito) + concepto/descripción + comprobante solo si
      ambos lados lo traen (FR-016). Comprobantes distintos con el resto igual
      son movimientos distintos.
    - **Entre formatos** (Excel↔PDF): el ancla es el saldo del extracto
      (fecha + importes + saldo); el comprobante nunca se usa (FR-017). En el
      BNA, que no persiste saldo, la terna fecha+importe+concepto solo marca
      candidatos: si no hay saldo que confirme, la fila se importa igual y se
      registra el fundamento (FR-019).
    - Emparejamiento **uno a uno** por disponibilidad: cada existente absorbe a
      lo sumo una fila entrante (FR-018)."""
    existentes = _existentes_del_rango(banco, movimientos)
    disponibles = [_campos(banco, e) for e in existentes]
    if cuenta is not None and banco == "bna":
        # FR-015: una fila histórica de cuenta DESCONOCIDA (`IdCuentaBancaria`
        # NULL) no puede absorber una entrante de cuenta conocida — podría ser
        # de otra cuenta del BNA, y perderíamos un movimiento legítimo. Solo se
        # deduplica contra existentes de la MISMA cuenta comprobada: las que
        # insertó la vía Excel/PDF con su `IdCuentaBancaria` y las históricas
        # cuya cuenta se reconstruyó (p. ej. `separar_cuentas_bna.py`). Así se
        # conservan las omisiones históricas con cuenta verificada y las
        # regresiones de TEC-006 (reconfirmar el mismo Excel deduplica).
        disponibles = [e for e in disponibles if e["idCuenta"] is not None and str(e["idCuenta"]) == str(cuenta)]
    usados = [False] * len(disponibles)

    def _mismo_formato(e: dict) -> bool:
        """Mismo formato de origen (FR-016). Una fila histórica/manual (sin
        `Origen` conocido) se trata como del mismo mundo que el Excel: las
        cargas anteriores a la vía PDF venían del importador de Excel o de
        altas manuales, así que reconfirmar ese Excel debe deduplicar contra
        ellas (TEC-006). Frente a un PDF, en cambio, no hay evidencia de que
        compartan numeración: es un cruce entre formatos (FR-017/FR-019)."""
        if formato is None:
            return False
        return e["formato"] == formato or (e["formato"] is None and formato == "excel")

    resultados: list[dict] = []
    for fila in movimientos:
        ci = _campos(banco, fila)
        match_idx = None
        candidato = False
        # 1) Mismo formato: duplicado confirmable por fecha + importe + concepto
        #    (+ comprobante solo si ambos lo traen). Uno a uno (FR-016/FR-018).
        for j, e in enumerate(disponibles):
            if usados[j] or not _mismo_formato(e):
                continue
            if ci["fecha"] != e["fecha"] or ci["montos"] != e["montos"] or ci["texto"] != e["texto"]:
                continue
            if ci["comprobante"] and e["comprobante"] and ci["comprobante"] != e["comprobante"]:
                continue  # misma plata/fecha/concepto, comprobante distinto = otro movimiento
            match_idx = j
            break
        # 2) Entre formatos: el ancla es el saldo del extracto, nunca el
        #    comprobante (FR-017). Solo confirma una omisión si hay UNA sola
        #    correspondencia por saldo (uno a uno única); con cero, varias o
        #    sin saldo utilizable queda como candidato y se importa con
        #    fundamento (FR-019), para no perder un movimiento legítimo.
        if match_idx is None:
            cruzados = [
                j for j, e in enumerate(disponibles)
                if not usados[j] and not _mismo_formato(e)
                and ci["fecha"] == e["fecha"] and ci["montos"] == e["montos"]
            ]
            con_saldo = [
                j for j in cruzados
                if ci["saldo"] is not None and disponibles[j]["saldo"] is not None
                and ci["saldo"] == disponibles[j]["saldo"]
            ]
            if len(con_saldo) == 1:
                match_idx = con_saldo[0]  # correspondencia única por saldo (FR-017)
            elif cruzados:
                candidato = True  # hay parecidos pero sin evidencia única: se importa con fundamento (FR-019)
        if match_idx is not None:
            usados[match_idx] = True
            resultados.append({"estado": "omitido", "fundamento": None})
        elif candidato:
            resultados.append({"estado": "insertado", "fundamento": _fundamento(banco)})
        else:
            resultados.append({"estado": "insertado", "fundamento": None})
    return resultados


def detectar_duplicados(banco: str, movimientos: list[dict], formato: str = "excel") -> list[bool]:
    """Compatibilidad: por índice, si la fila ya existe (se omitirá como duplicado).

    Usa el emparejamiento unificado de TEC-007 (`emparejar`): una fila importada
    con fundamento (FR-019) NO es un duplicado — se inserta —, así que cuenta
    como `False` acá (se verá como "nuevo" en la vista previa)."""
    return [r["estado"] == "omitido" for r in emparejar(banco, movimientos, formato)]


def previsualizar_confirmacion(banco: str, filename: str, contenido: bytes) -> dict:
    """Preview-only: parses and flags duplicates, writes nothing (US3)."""
    preview = excel_import.validar_y_previsualizar(filename, contenido)
    if not preview["valido"]:
        return preview

    movimientos = preview["movimientosPrevisualizados"]
    completos_idx = [i for i, m in enumerate(movimientos) if _es_completa(banco, m)]
    duplicados = detectar_duplicados(banco, [movimientos[i] for i in completos_idx])
    duplicado_por_idx = dict(zip(completos_idx, duplicados, strict=True))

    items = []
    nuevos = omitidos_duplicado = omitidos_incompletos = 0
    for i, m in enumerate(movimientos):
        if i not in duplicado_por_idx:
            estado = "omitidoIncompleto"
            omitidos_incompletos += 1
        elif duplicado_por_idx[i]:
            estado = "omitidoDuplicado"
            omitidos_duplicado += 1
        else:
            estado = "nuevo"
            nuevos += 1
        items.append({**m, "estado": estado})

    preview["movimientosPrevisualizados"] = items
    preview["resumen"] = {
        "nuevos": nuevos,
        "omitidosDuplicado": omitidos_duplicado,
        "omitidosIncompletos": omitidos_incompletos,
        "total": len(movimientos),
    }
    return preview


def _id_cuenta_bna_vigente() -> int:
    """El BNA cambio de numero de cuenta varias veces (`separar_cuentas_bna.py`
    reconstruyo el historico); toda carga nueva pertenece a la cuenta sin
    FechaBaja (la unica abierta hoy, 6150111899 a la fecha de esta migracion).
    Si en el futuro esa cuenta se da de baja y se abre otra, hay que cargar
    la cuenta nueva en `CuentasBancarias` antes de la primera carga."""
    fila = fetch_one(
        "SELECT IdCuentaBancaria FROM dbo.CuentasBancarias "
        "WHERE Banco = 'BNA' AND FechaBaja IS NULL"
    )
    if fila is None:
        raise ValueError("No hay ninguna cuenta BNA vigente en CuentasBancarias (FechaBaja IS NULL)")
    return fila["IdCuentaBancaria"]


def _insert_bna_statement(fila: dict, id_cuenta_bancaria: int):
    return (
        """
        INSERT INTO dbo.[Movimientos BNA]
            ([Fecha / Hora Mov#], [Nro# Comprobante], Concepto, Importe, IdCuentaBancaria, CertezaCuenta)
        OUTPUT INSERTED.IdMovimientoBNA
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            fila["fecha"],
            _to_float_or_none(fila.get("comprobante")),
            fila.get("concepto"),
            fila["importe"],
            id_cuenta_bancaria,
            "Alta",
        ),
    )


def _insert_galicia_statement(fila: dict):
    return (
        """
        INSERT INTO dbo.[Movimientos Galicia]
            (Fecha, [Descripción], [Débitos], [Créditos], [Número de Comprobante], Saldo)
        OUTPUT INSERTED.IdMovimiento
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            fila["fecha"],
            fila.get("descripcion"),
            fila.get("debitos"),
            fila.get("creditos"),
            _to_float_or_none(fila.get("numeroComprobante")),
            fila.get("saldo"),
        ),
    )


def _to_float_or_none(valor) -> float | None:
    if valor in (None, ""):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


GALICIA_CUENTA = "CC79883834"  # Galicia opera con una sola cuenta corriente


def _cuenta_de(banco: str) -> str:
    return str(_id_cuenta_bna_vigente()) if banco == "bna" else GALICIA_CUENTA


def _carga_existente(banco: str, cuenta: str, formato: str, huella: str) -> dict | None:
    """Identidad del archivo ya confirmado (FR-020): mismos bytes, banco, cuenta
    y formato. El nombre del archivo no forma parte de la identidad."""
    tabla_banco = "BNA" if banco == "bna" else "Galicia"
    fila = fetch_one(
        "SELECT IdCarga AS idCarga, CantidadCargados AS cargados, "
        "CantidadOmitidosDuplicado AS omitidosDuplicado, "
        "CantidadOmitidosIncompletos AS omitidosIncompletos, "
        "ResultadoJson AS resultadoJson "
        "FROM dbo.CargasResumenBancario "
        "WHERE Banco = ? AND Cuenta = ? AND Origen = ? AND HuellaSha256 = ?",
        (tabla_banco, cuenta, formato, huella),
    )
    return fila


def confirmar_carga(banco: str, filename: str, contenido: bytes) -> dict:
    """Re-parse, deduplicate and persist a BNA/Galicia summary (US1/US2, FR-001..FR-006)."""
    if banco not in BANCOS:
        raise ValueError(f"Banco desconocido: {banco}")

    preview = excel_import.validar_y_previsualizar(filename, contenido)
    if not preview["valido"]:
        return {"valido": False, "errores": preview["errores"]}

    movimientos = preview["movimientosPrevisualizados"]
    huella = hashlib.sha256(contenido).hexdigest()
    # TEC-004/TEC-007: el bloqueo por banco se toma ANTES de leer los existentes
    # y la identidad del archivo, y la lectura, los INSERT de movimientos, la
    # carga y los vínculos usan la misma conexión y transacción. Una segunda
    # confirmación simultánea del mismo banco espera y ve lo ya confirmado.
    with bank_statement_import_transaction(banco):
        resultado = _confirmar_en_transaccion(banco, filename, movimientos, "excel", huella)

    # Recién con la transacción confirmada, y solo si fue una carga nueva
    # (FR-021): el reintento del mismo archivo no vuelve a conciliar.
    if not resultado.get("reprocesado"):
        from src.features.tesoreria import auto_conciliacion  # 19/11/2026: Ley 25.413 se concilia sola

        auto_conciliacion.conciliar_en_segundo_plano()
    return resultado


def _confirmar_en_transaccion(
    banco: str, filename: str, movimientos: list[dict], formato: str, huella: str
) -> dict:
    tabla_banco = "BNA" if banco == "bna" else "Galicia"
    cuenta = _cuenta_de(banco)

    # Reintento del mismo archivo (FR-020): devuelve la carga original sin escribir.
    previa = _carga_existente(banco, cuenta, formato, huella)
    if previa is not None:
        total = previa["cargados"] + previa["omitidosDuplicado"] + previa["omitidosIncompletos"]
        return {
            "valido": True,
            "banco": banco,
            "idCarga": previa["idCarga"],
            "insertados": previa["cargados"],
            "omitidosDuplicado": previa["omitidosDuplicado"],
            "omitidosIncompletos": previa["omitidosIncompletos"],
            "total": total,
            "reprocesado": True,
        }

    completos_idx = [i for i, m in enumerate(movimientos) if _es_completa(banco, m)]
    completos = [movimientos[i] for i in completos_idx]
    empates = emparejar(banco, completos, formato, cuenta)

    nuevos = [(completos[k], empates[k]["fundamento"]) for k in range(len(completos)) if empates[k]["estado"] == "insertado"]
    omitidos_duplicado = sum(1 for e in empates if e["estado"] == "omitido")
    omitidos_incompletos = len(movimientos) - len(completos_idx)
    n = len(nuevos)

    # Un único INSERT por movimiento, luego la carga, luego un vínculo por
    # movimiento — todo en una sola transacción (FR-005/FR-021) para que un
    # fallo a mitad de camino no deje movimientos sin su carga o viceversa.
    # `resultados[0..n-1]` son los ids de movimiento; `resultados[n]` el IdCarga.
    if banco == "bna":
        id_cuenta_bancaria = int(cuenta)
        statements: list = [_insert_bna_statement(fila, id_cuenta_bancaria) for fila, _ in nuevos]
    else:
        statements = [_insert_galicia_statement(fila) for fila, _ in nuevos]
    statements.append(
        lambda resultados: (
            """
            INSERT INTO dbo.CargasResumenBancario
                (Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado,
                 CantidadOmitidosIncompletos, Origen, Cuenta, HuellaSha256)
            OUTPUT INSERTED.IdCarga
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tabla_banco, filename, n, omitidos_duplicado, omitidos_incompletos, formato, cuenta, huella),
        )
    )
    for i, (_, fundamento) in enumerate(nuevos):
        statements.append(
            lambda resultados, i=i, fundamento=fundamento: (
                """
                INSERT INTO dbo.CargasResumenBancario_Movimientos (IdCarga, Banco, IdMovimiento, Fundamento)
                VALUES (?, ?, ?, ?)
                """,
                (resultados[n], tabla_banco, resultados[i], fundamento),
            )
        )

    resultados = execute_write_transaction(statements)
    return {
        "valido": True,
        "banco": banco,
        "idCarga": resultados[n],
        "insertados": n,
        "omitidosDuplicado": omitidos_duplicado,
        "omitidosIncompletos": omitidos_incompletos,
        "total": len(movimientos),
        "reprocesado": False,
    }
