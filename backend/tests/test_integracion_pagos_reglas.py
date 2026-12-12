"""056 T009: reglas de la propagación (sin base de datos)."""

from datetime import date
from decimal import Decimal as D

import pytest

from src.features.integracion_pagos.reglas import Contexto, Factura, Medio, decidir, imputar_vencidas


def F(id_, saldo, venc, moneda="Pesos"):
    return Factura(id_, D(saldo), date(2026, *venc), moneda=moneda)


def test_orden_con_medio_unico_aplica_a_sus_facturas():
    ctx = Contexto(D("1000"), date(2026, 11, 11), medios=[Medio(1, 7, D("1000.00"))],
                   reparto_orden={7: [(50, D("600")), (51, D("400"))]})
    d = decidir(ctx)
    assert (d.accion, d.id_orden, d.id_medio, d.imputaciones) == ("aplicar", 7, 1, [(50, D("600")), (51, D("400"))])


def test_segundo_medio_cubre_lo_que_dejo_el_primero():
    medios = [Medio(1, 7, D("700"), acreditado=True), Medio(2, 7, D("300"))]
    ctx = Contexto(D("300"), date(2026, 12, 1), medios=medios, reparto_orden={7: [(50, D("600")), (51, D("400"))]})
    assert decidir(ctx).imputaciones == [(51, D("300"))]


def test_diferencia_de_centavos_no_aplica():
    ctx = Contexto(D("1312740.02"), date(2026, 12, 10), medios=[Medio(2, 1, D("1312739.97"))],
                   facturas=[F(9, "5000000", (11, 5))])
    d = decidir(ctx)
    assert d.accion == "pendiente" and "+0.05" in d.motivo  # nunca por aproximación ni a otras facturas


def test_dos_ordenes_por_el_mismo_importe_queda_pendiente():
    ctx = Contexto(D("500"), date(2026, 11, 11), medios=[Medio(1, 7, D("500")), Medio(2, 8, D("500"))])
    d = decidir(ctx)
    assert d.accion == "pendiente" and "más de una orden" in d.motivo


def test_numero_de_echeq_desempata():
    ctx = Contexto(D("500"), date(2026, 12, 1), numero_valor="128",
                   medios=[Medio(1, 7, D("500"), "128"), Medio(2, 8, D("500"), "129")], reparto_orden={7: [(1, D("500"))]})
    assert decidir(ctx).id_medio == 1


def test_sin_orden_vencidas_mas_viejas_primero():
    ctx = Contexto(D("150"), date(2026, 11, 20), facturas=[F(2, "100", (11, 10)), F(1, "100", (10, 1))])
    assert decidir(ctx).imputaciones == [(1, D("100")), (2, D("50"))]


def test_pago_mayor_que_la_deuda_queda_pendiente():
    d = decidir(Contexto(D("300"), date(2026, 11, 20), facturas=[F(1, "100", (10, 1))]))
    assert d.accion == "pendiente" and "anticipo" in d.motivo


def test_resumen_propio_se_propone():
    d = decidir(Contexto(D("100"), date(2026, 11, 20), resumen_propio=True, facturas=[F(1, "100", (10, 1))]))
    assert d.accion == "proponer"


def test_otra_moneda_se_propone_nd_nc():
    d = decidir(Contexto(D("100"), date(2026, 11, 20), facturas=[F(1, "100", (10, 1), "Dolares")]))
    assert d.accion == "proponer" and "cambio" in d.motivo


@pytest.mark.parametrize("cat", ["consignatario", "pastaje", "complemento-b", "canje", "socio", "aseguradora-multiple"])
def test_cuentas_excluidas(cat):
    d = decidir(Contexto(D("100"), date(2026, 11, 20), categoria=cat, facturas=[F(1, "100", (10, 1))]))
    assert d.accion == "nada" and d.motivo


def test_periodo_cerrado_y_ya_imputado():
    assert decidir(Contexto(D("1"), date(2026, 9, 1), corte=date(2026, 9, 30))).accion == "pendiente"
    assert "ya está imputado" in decidir(Contexto(D("1"), date(2026, 11, 1), ya_imputado=True)).motivo
    d = decidir(Contexto(D("100"), date(2026, 11, 20), corte=date(2026, 9, 30), facturas=[F(1, "100", (9, 1))]))
    assert d.accion == "pendiente" and "período cerrado" in d.motivo


def test_imputar_vencidas_exacto_al_centavo():
    assert imputar_vencidas(D("100.005"), [F(1, "100.01", (1, 1))]) == [(1, D("100.01"))]


def test_orden_posterior_al_debito_no_es_candidata():
    from datetime import date
    from decimal import Decimal as D
    from src.features.integracion_pagos import reglas as r
    ctx = r.Contexto(D("2500000"), date(2026, 11, 20),
                     medios=[r.Medio(6, 6, D("2500000"), fecha_orden=date(2026, 11, 18)),
                             r.Medio(20, 10, D("2500000"), fecha_orden=date(2026, 12, 3))])
    assert r.elegir_medio(ctx).id_orden == 6


def test_ya_imputado_solo_enlaza_la_orden():
    from datetime import date
    from decimal import Decimal as D
    from src.features.integracion_pagos import reglas as r
    ctx = r.Contexto(D("200000"), date(2026, 11, 20), ya_imputado=True, medios=[r.Medio(4, 4, D("200000"))])
    d = r.decidir(ctx)
    assert (d.accion, d.imputaciones, d.id_orden, d.id_medio) == ("aplicar", [], 4, 4)


def test_sin_facturas_pendientes_no_queda_para_decidir():
    d = decidir(Contexto(D("1152340.80"), date(2026, 11, 11)))
    assert d.accion == "nada"


def test_no_imputa_facturas_emitidas_mucho_despues_del_pago():
    from src.features.integracion_pagos.reglas import Factura
    ctx = Contexto(D("100"), date(2024, 10, 1), facturas=[Factura(1, D("500"), date(2026, 10, 31), date(2026, 10, 31))])
    assert decidir(ctx).accion == "nada"
    ctx = Contexto(D("500"), date(2026, 10, 1), es_banco=True,
                   facturas=[Factura(1, D("500"), date(2026, 10, 31), date(2026, 10, 31))])
    assert decidir(ctx).accion == "aplicar"  # comisión del banco: factura a fin del mismo mes
    ctx = Contexto(D("500"), date(2026, 10, 1), facturas=[Factura(1, D("500"), date(2026, 10, 31), date(2026, 10, 31))])
    assert decidir(ctx).accion == "nada"  # proveedor común: factura posterior al pago = anticipo


def test_cuenta_con_notas_de_credito_sin_imputar_solo_propone():
    from src.features.integracion_pagos.reglas import Factura
    ctx = Contexto(D("884932.61"), date(2026, 10, 9), deuda_cuenta=D("884932.11"),
                   facturas=[Factura(1, D("3550540.32"), date(2026, 9, 25), date(2026, 9, 25))])
    assert decidir(ctx).accion == "proponer"


def test_pago_parcial_sin_documento_solo_propone():
    from src.features.integracion_pagos.reglas import Factura
    ctx = Contexto(D("768143.40"), date(2026, 10, 8), facturas=[Factura(1, D("1591200.03"), date(2026, 10, 6), date(2026, 10, 6))])
    assert decidir(ctx).accion == "proponer"
    ctx = Contexto(D("1591200.03"), date(2026, 10, 8), facturas=[Factura(1, D("1591200.03"), date(2026, 10, 6), date(2026, 10, 6))])
    assert decidir(ctx).accion == "aplicar"


def test_factura_de_mas_de_un_anio_antes_solo_propone():
    from src.features.integracion_pagos.reglas import Factura
    ctx = Contexto(D("2014.50"), date(2021, 5, 6), facturas=[Factura(1, D("2014.50"), date(2017, 11, 27), date(2017, 11, 27))])
    assert decidir(ctx).accion == "proponer"


def test_pago_neto_de_retencion_va_a_la_factura_que_cierra():
    ctx = Contexto(D("950"), date(2026, 11, 10), facturas=[F(1, "300", (10, 1)), F(2, "1000", (11, 1))],
                   retenciones=[D("50")])
    d = decidir(ctx)
    assert d.accion == "proponer" and d.imputaciones == [(2, D("950.00"))]


def test_retencion_no_interviene_si_el_pago_cierra_solo():
    ctx = Contexto(D("300"), date(2026, 11, 10), facturas=[F(1, "300", (10, 1)), F(2, "350", (11, 1))],
                   retenciones=[D("50")])
    assert decidir(ctx).imputaciones == [(1, D("300"))]


def test_pastaje_no_se_imputa_solo():
    assert decidir(Contexto(D("100"), date(2026, 11, 10), categoria="pastaje")).accion == "nada"
