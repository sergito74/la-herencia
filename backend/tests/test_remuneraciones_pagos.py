from decimal import Decimal

import pytest

from src.features.remuneraciones import pagos


def _liq(i, contacto, fecha, neto):
    return {"idSalario": i, "idContacto": contacto, "empleado": "Marcelo Sierra", "fecha": fecha, "periodo": "Octubre 2026", "neto": neto}


def test_no_mezcla_empleados(monkeypatch):
    monkeypatch.setattr(pagos, "fetch_all", lambda *a: [_liq(1, 374, "2026-10-31", 100), _liq(2, 397, "2026-10-31", 100)])
    with pytest.raises(ValueError):
        pagos.liquidaciones([1, 2])


def test_falta_descuenta_lo_ya_vinculado(monkeypatch):
    monkeypatch.setattr(pagos, "fetch_all", lambda *a: [_liq(1, 374, "2026-09-30", 1000), _liq(2, 374, "2026-10-31", 500)])
    monkeypatch.setattr(pagos, "pagos_de", lambda ids: {1: [{"importe": 1000}], 2: [{"importe": 200}]})
    ls = pagos.liquidaciones([1, 2])
    assert [(l["idSalario"], l["falta"]) for l in ls] == [(2, Decimal("300.00"))]


def test_pago_en_caja_es_pago_al_empleado_no_gasto():
    from types import SimpleNamespace

    op = pagos._operacion_caja([_liq(1, 374, "2026-10-31", 100)],
                               SimpleNamespace(caja="giamigli-sa", fecha="2026-11-18", importe=Decimal("100"), cuenta="B"))
    assert op.tipo == "pago" and op.idContacto == 374 and op.idsSalario == [1] and not op.repartos and not op.aplicaciones


def test_un_solo_asiento_del_socio(monkeypatch):
    monkeypatch.setattr("src.features.cuentas_socios.repository.fetch_one", lambda *_: {"x": 1})
    monkeypatch.setattr("src.features.cuentas_socios.valuacion.a_fecha",
                        lambda *_: {"importeUSD": 0.15, "importeKgCarne": 0.05})
    from types import SimpleNamespace

    monkeypatch.setattr(pagos, "liquidaciones", lambda ids: [
        {**_liq(1, 374, "2026-09-30", 100), "falta": Decimal("100")}, {**_liq(2, 374, "2026-10-31", 50), "falta": Decimal("50")}])
    lotes = []
    monkeypatch.setattr(pagos, "execute_write_transaction", lambda ops: lotes.append(ops) or [7])
    datos = SimpleNamespace(idSocio=1, fecha="2026-11-18", importe=Decimal("150"), medio="ICBC")
    assert pagos.pagar_por_socio([1, 2], datos, "sergio") == {"pagadas": [1, 2]}
    resueltos = [op([7]) if callable(op) else op for op in lotes[0][1:]]
    filas = [r for r in resueltos if "RemuneracionesPagos" in r[0]]
    assert len(lotes) == 1 and [f[1][0] for f in filas] == [1, 2] and all(f[1][2] == 7 for f in filas)


def test_medios_propios_de_cada_socio():
    from src.features.cuentas_socios.repository import medios_de, validar_medio

    assert medios_de(1) == ["Galicia", "ICBC", "Mercado Pago", "Efectivo del socio"]
    assert "Supervielle" in medios_de(2)
    with pytest.raises(ValueError):
        validar_medio(1, "Banco Nación")


def _op_sueldo(**extra):
    from src.features.cajas_efectivo.schemas import OperacionCaja

    datos = dict(tipo="pago", caja="giamigli-sa", fecha="2026-12-21", importe="300", concepto="Sueldo",
                 cuenta="B", idContacto=374, idsSalario=[1, 2])
    datos.update(extra)
    return OperacionCaja(**datos)


def test_pago_de_sueldo_desde_caja_no_lleva_facturas():
    from pydantic import ValidationError

    assert _op_sueldo().idsSalario == [1, 2]
    with pytest.raises(ValidationError):
        _op_sueldo(tipo="cobro")
    with pytest.raises(ValidationError):
        _op_sueldo(aplicaciones=[{"tipoDocumento": "CompraDeuda", "idDocumento": 9, "importeAplicado": "300"}])


def test_caja_reparte_el_pago_entre_recibos_del_empleado(monkeypatch):
    from src.features.cajas_efectivo import service

    monkeypatch.setattr(pagos, "liquidaciones", lambda ids: [
        {**_liq(1, 374, "2026-10-31", 200), "falta": Decimal("200")}, {**_liq(2, 374, "2026-11-30", 500), "falta": Decimal("500")}])
    partes = service._validar_recibos(_op_sueldo())
    assert [(p["idSalario"], p["importe"]) for p in partes] == [(1, "200.00"), (2, "100.00")]
    with pytest.raises(ValueError):
        service._validar_recibos(_op_sueldo(idContacto=375))
    with pytest.raises(ValueError):
        service._validar_recibos(_op_sueldo(importe="800"))
