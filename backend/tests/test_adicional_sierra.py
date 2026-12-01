from decimal import Decimal
import pytest
from src.features.remuneraciones.adicional import calcular,multiplo_cinco


def test_formula_y_redondeo_al_multiplo_mas_cercano():
    assert multiplo_cinco("12.5")==15
    assert multiplo_cinco("12.49")==10
    r=calcular(1396407)
    assert r["adicional"]==418920
    assert r["feriados"]==118695
    assert r["totalAdicional"]==538000
    assert r["totalACobrar"]==1934407
    assert calcular(1396407)["redondeo"]==385
    assert calcular(1299)["totalAdicional"] == 1000


def test_reproduce_fila_90_planilla():
    r=calcular("1333031.00")
    assert r["adicional"]==399910 and r["feriados"]==113310
    assert r["totalAdicional"]==513000


def test_no_acepta_total_negativo():
    with pytest.raises(ValueError):calcular(-1)
    assert calcular(0)["totalAdicional"]==0


def test_base_excluye_bonificacion_ya_registrada(monkeypatch):
    from src.features.remuneraciones import adicional as a
    def leer(sql,params):
        if "AS cuil" in sql:
            assert "-ISNULL(r.[Bonificacion adicional],0) AS neto" in sql
            return {"idContacto":374,"cuil":"20132391670","periodo":"Octubre 2026","neto":1000,"registrado":400}
        if "RemuneracionesAdicionalCalculo" in sql:
            return {"redondeo":15}
        return None
    monkeypatch.setattr(a,"fetch_one",leer)
    r=a.obtener(123)
    assert r["netoRecibo"]==1000 and r["totalAdicional"]==400
    assert r["totalACobrar"]==1400



def test_adicional_historico_separado_no_se_duplica(monkeypatch):
    from src.features.remuneraciones import adicional as a
    def leer(sql,params):
        if "AS cuil" in sql:
            return {"idContacto":374,"cuil":"20132391670","periodo":"Agosto 2026","neto":1333031,"registrado":0}
        if "[Periodo liquidado]=?" in sql:
            return {"id":99,"importe":513000}
        return None
    monkeypatch.setattr(a,"fetch_one",leer)
    dato=a.obtener(1)
    assert dato["adicionalSeparado"]==99 and dato["puedeGuardar"] is False
    monkeypatch.setattr(a,"execute_write",lambda *a:pytest.fail("No debe escribir"))
    with pytest.raises(ValueError,match="ya está registrado"):
        a.guardar.__wrapped__(1,"prueba")



def test_guardar_actualiza_una_bonificacion_sin_otro_sueldo(monkeypatch):
    from src.features.remuneraciones import adicional as a
    from src.features.trabajos_eventuales import repository as t
    from src.features.auditoria_cuentas import bimonetaria
    dato={"idSalario":1,"periodo":"Octubre 2026","registrado":0,"puedeGuardar":True,**a.calcular(1396407)}
    monkeypatch.setattr(a,"obtener",lambda *x:dato)
    monkeypatch.setattr(a,"fetch_one",lambda sql,p: {"importe":0} if "SUM(Importe)" in sql else None)
    escritos=[]
    monkeypatch.setattr(a,"execute_write",lambda sql,p:escritos.append((sql,p)))
    monkeypatch.setattr(t,"auditar",lambda *a:None)
    monkeypatch.setattr(bimonetaria,"invalidar",lambda:None)
    a.guardar.__wrapped__(1,"prueba",Decimal("-615"))
    sueldo=[x for x in escritos if "dbo.Remuneraciones SET" in x[0]]
    assert len(sueldo)==1 and sueldo[0][1]==(537000.0,1)
    assert escritos[1][1][3:5] == (-615.0, 537000.0)
    assert not any("INSERT INTO dbo.Remuneraciones " in sql for sql,p in escritos)


@pytest.mark.parametrize("id_pago", [22, None])
def test_editar_asiento_corrige_el_pago_vinculado_y_respeta_el_historico(monkeypatch, id_pago):
    from datetime import date

    from src.features.auditoria_cuentas import bimonetaria
    from src.features.remuneraciones import adicional
    from src.features.trabajos_eventuales import repository

    pago = {"IdMovimiento": 44, "IdPagoEfectivo": id_pago, "Importe": -537700, "puedeEditar": True}
    dato = {"pagoCaja": pago, "adicionalSeparado": None, "tieneCalculo": True, "registrado": 538000}
    monkeypatch.setattr(adicional, "obtener", lambda _: dato)
    monkeypatch.setattr(repository, "auditar", lambda *_: None)
    monkeypatch.setattr(bimonetaria, "invalidar", lambda: None)
    escritos = []
    monkeypatch.setattr(adicional, "execute_write", lambda sql, params: escritos.append((sql, params)) or 1)
    fecha = date(2026, 11, 30)

    adicional.editar_pago_caja_giamigli.__wrapped__(1, 44, fecha, "A", "prueba")

    if id_pago is None:
        assert len(escritos) == 1
        assert "SET Fecha=?, Cuenta=? " in escritos[0][0]
        assert escritos[0][1] == (fecha, "A", 44)
    else:
        assert len(escritos) == 2
        assert escritos[0][1] == (fecha, "White", 538000, id_pago)
        assert escritos[1][1] == (fecha, "A", -538000, 44, id_pago)


def test_no_edita_un_asiento_distinto_del_que_se_abrio(monkeypatch):
    from src.features.remuneraciones import adicional

    monkeypatch.setattr(adicional, "obtener", lambda _: {
        "pagoCaja": {"IdMovimiento": 44, "puedeEditar": True},
    })
    monkeypatch.setattr(adicional, "execute_write", lambda *_: pytest.fail("No debe escribir"))
    with pytest.raises(ValueError, match="ya no está disponible"):
        adicional.editar_pago_caja_giamigli.__wrapped__(1, 43, None, "A", "prueba")
