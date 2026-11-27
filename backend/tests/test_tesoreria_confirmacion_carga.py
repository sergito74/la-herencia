from datetime import date, datetime
from decimal import Decimal

from src.features.tesoreria import confirmacion_carga


def test_normalizar_concepto_colapsa_espacios_y_mayusculas():
    assert confirmacion_carga._normalizar_concepto("  Gravamen   Ley  25413 ") == "GRAVAMEN LEY 25413"
    assert confirmacion_carga._normalizar_concepto(None) == ""


def test_detectar_duplicados_bna_marca_coincidencia_exacta(monkeypatch):
    existente = {
        "fecha": date(2026, 1, 19),
        "importe": 5107397.26,
        "concepto": "PLAZO FIJO",
        "comprobante": "81415",
        "formato": "excel",
    }
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [existente])

    nuevo = {"fecha": date(2026, 1, 20), "importe": 100.0, "concepto": "OTRO", "comprobante": None}
    igual = {"fecha": date(2026, 1, 19), "importe": 5107397.26, "concepto": "  plazo   fijo ", "comprobante": "81415"}
    resultado = confirmacion_carga.detectar_duplicados("bna", [nuevo, igual])
    assert resultado == [False, True]


def test_detectar_duplicados_no_marca_falso_positivo_por_importe_o_fecha(monkeypatch):
    existente = {
        "fecha": date(2026, 1, 19),
        "importe": 100.0,
        "concepto": "IMPUESTO",
        "comprobante": None,
    }
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [existente])

    mismo_importe_otro_concepto = {"fecha": date(2026, 1, 19), "importe": 100.0, "concepto": "OTRO", "comprobante": None}
    mismo_concepto_otra_fecha = {"fecha": date(2026, 1, 20), "importe": 100.0, "concepto": "IMPUESTO", "comprobante": None}
    resultado = confirmacion_carga.detectar_duplicados(
        "bna", [mismo_importe_otro_concepto, mismo_concepto_otra_fecha]
    )
    assert resultado == [False, False]


def test_detectar_duplicados_galicia_usa_debitos_creditos_y_comprobante(monkeypatch):
    existente = {
        "fecha": date(2026, 8, 20),
        "debitos": 46044.04,
        "creditos": None,
        "descripcion": "Trf Inmed Proveed",
        "numeroComprobante": "57808209",
        "formato": "excel",
    }
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [existente])

    igual = {"fecha": date(2026, 8, 20), "debitos": 46044.04, "creditos": None, "descripcion": "TRF INMED PROVEED", "numeroComprobante": "57808209"}
    distinto_comprobante = {"fecha": date(2026, 8, 20), "debitos": 46044.04, "creditos": None, "descripcion": "Trf Inmed Proveed", "numeroComprobante": "OTRO"}
    resultado = confirmacion_carga.detectar_duplicados("galicia", [igual, distinto_comprobante])
    assert resultado == [True, False]


def test_detectar_duplicados_sin_movimientos_no_consulta_la_base(monkeypatch):
    llamado = []
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: llamado.append(1) or [])
    resultado = confirmacion_carga.detectar_duplicados("bna", [{"fecha": None, "importe": None}])
    assert resultado == [False]
    assert llamado == []


def test_detectar_duplicados_compara_decimal_de_sql_server_contra_float_del_excel(monkeypatch):
    """Regresión: `fetch_all` devuelve `money`/`datetime` de SQL Server como
    `Decimal`/`datetime`, mientras el preview de Excel trae `float`/`date` —
    comparar esos tipos directamente en Python nunca lanza error, solo
    siempre da `False`, así que ningún duplicado real se detectaba nunca
    (encontrado corriendo T025 contra `WC` real, 2026-09-22)."""
    existente_sql_server = {
        "fecha": datetime(2026, 9, 1, 0, 0),
        "debitos": Decimal("1234.56"),
        "creditos": None,
        "descripcion": "PRUEBA T025 CARGA EXCEL 013",
        "numeroComprobante": "999001",
        "formato": "excel",
    }
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [existente_sql_server])

    fila_excel = {
        "fecha": date(2026, 9, 1),
        "debitos": 1234.56,
        "creditos": None,
        "descripcion": "PRUEBA T025 CARGA EXCEL 013",
        "numeroComprobante": "999001",
    }
    assert confirmacion_carga.detectar_duplicados("galicia", [fila_excel]) == [True]


def test_detectar_duplicados_compara_comprobante_numerico_de_sql_server_contra_texto_del_excel(monkeypatch):
    """Regresión: `Nro# Comprobante`/`Número de Comprobante` son columnas
    `float` en SQL Server, así que un comprobante real vuelve como
    `999001.0`, mientras el preview de Excel lo trae como texto `"999001"` —
    `str(999001.0) != "999001"` (encontrado corriendo T025 contra `WC` real,
    2026-09-22, junto al bug de Decimal/datetime)."""
    existente_sql_server = {
        "fecha": datetime(2026, 9, 1, 0, 0),
        "debitos": Decimal("1234.5600"),
        "creditos": None,
        "descripcion": "PRUEBA CON COMPROBANTE",
        "numeroComprobante": 999001.0,
        "formato": "excel",
    }
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [existente_sql_server])

    fila_excel = {
        "fecha": date(2026, 9, 1),
        "debitos": 1234.56,
        "creditos": None,
        "descripcion": "PRUEBA CON COMPROBANTE",
        "numeroComprobante": "999001",
    }
    assert confirmacion_carga.detectar_duplicados("galicia", [fila_excel]) == [True]


def test_es_completa_exige_fecha_y_el_campo_de_importe_del_banco():
    assert confirmacion_carga._es_completa("bna", {"fecha": date(2026, 1, 1), "importe": 10.0}) is True
    assert confirmacion_carga._es_completa("bna", {"fecha": None, "importe": 10.0}) is False
    assert confirmacion_carga._es_completa("bna", {"fecha": date(2026, 1, 1), "importe": None}) is False
    assert confirmacion_carga._es_completa("galicia", {"fecha": date(2026, 1, 1), "debitos": None, "creditos": 5.0}) is True
    assert confirmacion_carga._es_completa("galicia", {"fecha": date(2026, 1, 1), "debitos": None, "creditos": None}) is False


# --- TEC-005 / TEC-006 (26/11/2026) -------------------------------------------------


def _xlsx_galicia(fechas) -> bytes:
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Movimientos"
    ws.append(["Fecha", "Descripción", "Débitos", "Créditos", "Saldo", "Número de Comprobante"])
    for i, f in enumerate(fechas):
        ws.append([f, f"MOV {i}", 10.0 + i, None, 0.0, None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_tec005_normalizar_fecha_conserva_el_dia_y_descarta_la_hora():
    from src.features.tesoreria.excel_import import normalizar_fecha

    assert normalizar_fecha(datetime(2026, 11, 28, 17, 42, 13)) == date(2026, 11, 28)
    assert normalizar_fecha("2026-11-28T17:42:13") == date(2026, 11, 28)
    assert normalizar_fecha("2026-11-28 23:59:59") == date(2026, 11, 28)
    assert normalizar_fecha("28/11/2026") == date(2026, 11, 28)
    assert normalizar_fecha(date(2026, 11, 28)) == date(2026, 11, 28)
    for invalida in ("31/02/2026", "mañana", "", "2026-13-01T10:00", 45000):
        assert normalizar_fecha(invalida) is None


def test_tec005_galicia_celda_fecha_hora_y_texto_iso_cuentan_igual_en_preview(monkeypatch):
    contenido = _xlsx_galicia([datetime(2026, 11, 28, 17, 42, 13), "2026-11-28T17:42:13", "no es fecha"])
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [])
    preview = confirmacion_carga.previsualizar_confirmacion("galicia", "g.xlsx", contenido)
    fechas = [m["fecha"] for m in preview["movimientosPrevisualizados"]]
    assert fechas == [date(2026, 11, 28), date(2026, 11, 28), None]
    assert all(type(f) is date for f in fechas[:2])  # sin hora: se guarda a medianoche
    assert preview["resumen"] == {"nuevos": 2, "omitidosDuplicado": 0, "omitidosIncompletos": 1, "total": 3}


def test_tec005_listado_galicia_tolera_fila_historica_con_hora():
    from src.features.tesoreria.schemas import MovimientoGalicia

    m = MovimientoGalicia(idMovimiento=1, fecha=datetime(2026, 11, 28, 17, 42, 13))
    assert m.fecha == date(2026, 11, 28)


def test_tec006_rango_incluye_todo_el_ultimo_dia_con_fin_exclusivo():
    inicio, fin = confirmacion_carga._rango_existentes([date(2026, 11, 29), date(2026, 11, 27)])
    assert inicio == datetime(2026, 11, 27)
    assert fin == datetime(2026, 11, 30)
    inicio, fin = confirmacion_carga._rango_existentes([date(2026, 12, 31)])
    assert fin == datetime(2027, 1, 1)  # cambio de año
    inicio, fin = confirmacion_carga._rango_existentes([date(9999, 12, 31)])
    assert inicio == datetime(9999, 12, 31) and fin is None


def test_tec006_consulta_usa_mayor_igual_y_menor_estricto(monkeypatch):
    llamadas = []
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda sql, p: llamadas.append((sql, p)) or [])
    confirmacion_carga.detectar_duplicados("bna", [{"fecha": date(2026, 11, 29), "importe": 1.0, "concepto": "X"}])
    sql, params = llamadas[0]
    assert "BETWEEN" not in sql and ">= ?" in sql and "< ?" in sql
    assert params == (datetime(2026, 11, 29), datetime(2026, 11, 30))
    llamadas.clear()
    confirmacion_carga.detectar_duplicados("galicia", [{"fecha": date(9999, 12, 31), "debitos": 1.0}])
    sql, params = llamadas[0]
    assert "< ?" not in sql and params == (datetime(9999, 12, 31),)


def test_tec006_existente_con_hora_del_ultimo_dia_es_duplicado(monkeypatch):
    existente = {"fecha": datetime(2026, 11, 29, 15, 20), "importe": Decimal("-50.00"), "concepto": "COMISION", "comprobante": 1.0, "formato": "excel"}
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [existente])
    fila = {"fecha": date(2026, 11, 29), "importe": -50.0, "concepto": "COMISION", "comprobante": "1"}
    assert confirmacion_carga.detectar_duplicados("bna", [fila]) == [True]


# --- T031 / FR-006: fecha vacía con datos cuenta como incompleta ----------------------


def test_t031_galicia_fila_con_importe_y_fecha_vacia_es_incompleta(monkeypatch):
    """FR-006: una fila con datos (importe/descripción) pero fecha vacía debe
    contarse como incompleta, igual que una fecha inválida; no debe
    descartarse en silencio antes de contabilizarla (T031)."""
    contenido = _xlsx_galicia([date(2026, 11, 28), "31/02/2026", None])
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: [])
    preview = confirmacion_carga.previsualizar_confirmacion("galicia", "g.xlsx", contenido)
    movimientos = preview["movimientosPrevisualizados"]
    assert len(movimientos) == 3
    assert [m["fecha"] for m in movimientos] == [date(2026, 11, 28), None, None]
    estados = [m["estado"] for m in movimientos]
    assert estados == ["nuevo", "omitidoIncompleto", "omitidoIncompleto"]
    assert preview["resumen"] == {
        "nuevos": 1,
        "omitidosDuplicado": 0,
        "omitidosIncompletos": 2,
        "total": 3,
    }


def test_t031_galicia_fila_separadora_vacia_se_sigue_salteando():
    """Se preserva el tratamiento de la fila separadora realmente vacía (sin
    fecha ni datos): esa sí se descarta antes de contabilizarla."""
    import io

    import openpyxl

    from src.features.tesoreria import excel_import

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Movimientos"
    ws.append(["Fecha", "Descripción", "Débitos", "Créditos", "Saldo", "Número de Comprobante"])
    ws.append([date(2026, 11, 28), "MOV REAL", 10.0, None, 0.0, None])
    ws.append([None, None, None, None, None, None])  # separador realmente vacío
    buf = io.BytesIO()
    wb.save(buf)

    preview = excel_import.validar_y_previsualizar("g.xlsx", buf.getvalue())
    assert len(preview["movimientosPrevisualizados"]) == 1
    assert preview["movimientosPrevisualizados"][0]["fecha"] == date(2026, 11, 28)


# --- T038 / TEC-007: emparejamiento automático unificado Excel/PDF --------------------


def _bna(dia, importe, concepto, comp=None, saldo=None, formato=None, idCuenta=None):
    return {"fecha": date(2026, 11, dia), "importe": importe, "concepto": concepto,
            "comprobante": comp, "saldo": saldo, "formato": formato, "idCuenta": idCuenta}


def _gal(dia, deb, cred, desc, saldo=None, comp=None, formato=None):
    return {"fecha": date(2026, 11, dia), "debitos": deb, "creditos": cred, "descripcion": desc,
            "numeroComprobante": comp, "saldo": saldo, "formato": formato}


def _emparejar(monkeypatch, banco, movs, formato, existentes, cuenta=None):
    monkeypatch.setattr(confirmacion_carga, "fetch_all", lambda *a, **k: existentes)
    return confirmacion_carga.emparejar(banco, movs, formato, cuenta)


def _estados(r):
    return [x["estado"] for x in r]


def test_t038_mismo_formato_comprobante_igual_es_duplicado(monkeypatch):
    r = _emparejar(monkeypatch, "bna", [_bna(20, -100.0, "COMISION", "1")], "excel",
                   [_bna(20, -100.0, "COMISION", "1", formato="excel")])
    assert _estados(r) == ["omitido"] and r[0]["fundamento"] is None


def test_t038_mismo_formato_comprobante_distinto_son_dos_movimientos(monkeypatch):
    """FR-016: mismo formato, mismo importe/fecha/concepto pero comprobante distinto = otro movimiento."""
    r = _emparejar(monkeypatch, "bna", [_bna(20, -100.0, "COMISION", "2")], "excel",
                   [_bna(20, -100.0, "COMISION", "1", formato="excel")])
    assert _estados(r) == ["insertado"] and r[0]["fundamento"] is None


def test_t038_bna_entre_formatos_con_saldo_empareja_en_ambos_ordenes(monkeypatch):
    """FR-017: comprobantes distintos ('1699' vs '26103001'), misma fecha/importe/saldo → 1 movimiento."""
    entrante = _bna(21, -5.0, "IMPUESTO", "26103001", saldo=1000.0)
    r = _emparejar(monkeypatch, "bna", [entrante], "pdf",
                   [_bna(21, -5.0, "IMPUESTO", "1699", saldo=1000.0, formato="excel")])
    assert _estados(r) == ["omitido"]
    entrante2 = _bna(21, -5.0, "IMPUESTO", "1699", saldo=1000.0)
    r2 = _emparejar(monkeypatch, "bna", [entrante2], "excel",
                    [_bna(21, -5.0, "IMPUESTO", "26103001", saldo=1000.0, formato="pdf")])
    assert _estados(r2) == ["omitido"]


def test_t038_bna_entre_formatos_sin_saldo_importa_con_fundamento_aun_candidato_unico(monkeypatch):
    """FR-019: sin saldo ni comprobante común, fecha+importe+concepto solo da candidato → se importa con fundamento."""
    r = _emparejar(monkeypatch, "bna", [_bna(21, -5.0, "IMPUESTO", "26103001")], "pdf",
                   [_bna(21, -5.0, "IMPUESTO", "1699", formato="excel")])
    assert _estados(r) == ["insertado"] and r[0]["fundamento"]


def test_t038_galicia_entre_formatos_por_saldo_en_ambos_ordenes(monkeypatch):
    """SC-006: la descripción difiere entre formatos; el ancla es fecha+débito/crédito+saldo."""
    r = _emparejar(monkeypatch, "galicia", [_gal(22, 46044.04, None, "Transferencia", saldo=5000.0)], "pdf",
                   [_gal(22, 46044.04, None, "Trf Inmed Proveed", saldo=5000.0, formato="excel")])
    assert _estados(r) == ["omitido"]
    r2 = _emparejar(monkeypatch, "galicia", [_gal(22, 46044.04, None, "Trf Inmed Proveed", saldo=5000.0)], "excel",
                    [_gal(22, 46044.04, None, "Transferencia", saldo=5000.0, formato="pdf")])
    assert _estados(r2) == ["omitido"]


def test_t038_repetidos_legitimos_uno_a_uno(monkeypatch):
    """FR-018: dos débitos idénticos el mismo día (sin comprobante) se emparejan uno a uno."""
    r = _emparejar(monkeypatch, "bna",
                   [_bna(24, -1.0, "A"), _bna(24, -1.0, "A"), _bna(24, -1.0, "A")], "excel",
                   [_bna(24, -1.0, "A", formato="excel"), _bna(24, -1.0, "A", formato="excel")])
    assert _estados(r) == ["omitido", "omitido", "insertado"]


def test_t038_coincidencias_multiples_una_omitida_una_insertada(monkeypatch):
    r = _emparejar(monkeypatch, "bna", [_bna(25, -2.0, "B"), _bna(25, -2.0, "B")], "excel",
                   [_bna(25, -2.0, "B", formato="excel")])
    assert _estados(r) == ["omitido", "insertado"]


def test_t038_evidencia_insuficiente_historico_importa_con_fundamento(monkeypatch):
    """FR-019/SC-008: fila histórica (sin formato, sin saldo) → importada con fundamento; ninguna pendiente (FR-014)."""
    r = _emparejar(monkeypatch, "bna", [_bna(26, -9.0, "GASTO", "5")], "pdf",
                   [_bna(26, -9.0, "GASTO", None, formato=None)])
    assert _estados(r) == ["insertado"] and r[0]["fundamento"]
    assert all(x["estado"] in ("insertado", "omitido") for x in r)


# --- FR-015: una fila histórica de cuenta desconocida no absorbe una entrante de cuenta conocida ---


def test_fr015_bna_historica_sin_cuenta_no_absorbe_entrante_de_cuenta_7(monkeypatch):
    """FR-015: una fila histórica del BNA con cuenta desconocida (IdCuentaBancaria NULL)
    no puede absorber una entrante de la cuenta conocida 7 — podría ser de otra cuenta.
    Se importa (no se pierde) en vez de omitirse como duplicado."""
    r = _emparejar(monkeypatch, "bna", [_bna(20, -100.0, "COMISION", "1")], "excel",
                   [_bna(20, -100.0, "COMISION", "1", formato=None, idCuenta=None)], cuenta=7)
    assert _estados(r) == ["insertado"] and r[0]["fundamento"] is None


def test_fr015_bna_historica_con_cuenta_7_comprobada_si_deduplica(monkeypatch):
    """FR-015: una fila histórica con la MISMA cuenta comprobada (7) sí deduplica
    la entrante de la cuenta 7 (se conservan las omisiones históricas con cuenta verificada)."""
    r = _emparejar(monkeypatch, "bna", [_bna(20, -100.0, "COMISION", "1")], "excel",
                   [_bna(20, -100.0, "COMISION", "1", formato=None, idCuenta=7)], cuenta=7)
    assert _estados(r) == ["omitido"]


def test_fr015_bna_historica_de_otra_cuenta_no_deduplica(monkeypatch):
    """FR-015: una fila histórica de OTRA cuenta (9) no deduplica la entrante de la cuenta 7."""
    r = _emparejar(monkeypatch, "bna", [_bna(20, -100.0, "COMISION", "1")], "excel",
                   [_bna(20, -100.0, "COMISION", "1", formato="excel", idCuenta=9)], cuenta=7)
    assert _estados(r) == ["insertado"]


def test_fr015_tec006_reconfirmar_excel_de_cuenta_7_sigue_deduplicando(monkeypatch):
    """TEC-006 preservado: reconfirmar el mismo Excel (fila ya insertada con IdCuentaBancaria 7)
    sigue deduplicando contra ella."""
    r = _emparejar(monkeypatch, "bna", [_bna(20, -100.0, "COMISION", "1")], "excel",
                   [_bna(20, -100.0, "COMISION", "1", formato="excel", idCuenta=7)], cuenta=7)
    assert _estados(r) == ["omitido"]
