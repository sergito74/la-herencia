"""034 (T027/T028): invariantes de la vista completa con datos sintéticos."""
import json
from pathlib import Path

import pytest

from src.features.tarjetas import compensaciones

CONTACTOS_TARJETA = (372, 373, 503, 532, 533)
UATRE = 315
BIDCOM = 522  # pago con la billetera de Mercado Pago del 09/02/2024 ($ 499,69), cuenta ML cargada después de 034
ORIGENES_NUEVOS = ("Tarjeta consumo", "Tarjeta cargo", "Tarjeta devolución", "Tarjeta pago", "Mercado Pago")
FLUJO_CAJA = Path(__file__).resolve().parents[1] / "src" / "features" / "flujo_caja"
SNAPSHOT = Path(r"C:\Users\Sergio\Documents\La Herencia\Administracion y gestion\Auditoria cuentas corrientes\instantanea_034_antes.json")


def test_consumos_de_tarjeta_igual_a_vinculados_mas_resto_mas_sin_proveedor(consulta_vista_cuenta):
    """FR-018 / SC-008: la deuda de consumos tiene su contrapartida en el proveedor, o queda señalada sin proveedor."""
    fila, = consulta_vista_cuenta(
        """
        SELECT ROUND(SUM(x.imp), 2) AS consumos, ROUND(SUM(x.vinc), 2) AS vinculado,
               ROUND(SUM(CASE WHEN x.ic IS NOT NULL THEN x.imp - x.vinc ELSE 0 END), 2) AS resto_con_proveedor,
               ROUND(SUM(CASE WHEN x.ic IS NULL THEN x.imp - x.vinc ELSE 0 END), 2) AS sin_proveedor
        FROM (SELECT l.Importe AS imp, l.IdContacto AS ic,
                     ISNULL((SELECT SUM(v.ImporteImputado) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
                             WHERE v.IdLineaConsumo = l.IdLineaConsumo), 0) AS vinc
              FROM dbo.Tarjetas_Resumenes_Lineas l JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen = l.IdResumen
              WHERE ISNULL(r.EstadoResumen, '') <> 'Cerrado') x
        """, ())
    assert fila == {"consumos": 180, "vinculado": 60, "resto_con_proveedor": 40, "sin_proveedor": 80}
    contrapartidas = consulta_vista_cuenta("""
        SELECT Origen, Credito FROM dbo.vw_MovimientosCuenta_Base
        WHERE IdContacto = 700 AND Origen IN ('Tarjetas', 'Tarjeta sin imputar')
        ORDER BY Credito DESC
    """)
    assert contrapartidas == [{"Origen": "Tarjetas", "Credito": 60}, {"Origen": "Tarjeta sin imputar", "Credito": 40}]


def test_ningun_pago_de_resumen_esta_asignado_a_un_proveedor(consulta_vista_cuenta):
    """FR-010a: los pagos bancarios de resúmenes van solo a contactos de tarjeta (o a la cuenta de la administración anterior)."""
    anteriores = [r["IdContactoAnterior"] for r in consulta_vista_cuenta(
        "SELECT IdContactoAnterior FROM dbo.TarjetasContacto WHERE IdContactoAnterior IS NOT NULL")]
    permitidos = set(CONTACTOS_TARJETA) | set(anteriores)
    pagos = consulta_vista_cuenta(
        """
        SELECT p.IdPago, p.Origen, COALESCE(b.IdContacto, g.IdContacto) AS contacto
        FROM dbo.Tarjetas_Resumenes_Pagos p
        LEFT JOIN dbo.[Movimientos BNA] b ON p.Origen = 'BNA' AND b.IdMovimientoBNA = p.IdMovimientoOrigen
        LEFT JOIN dbo.[Movimientos Galicia] g ON p.Origen = 'Galicia' AND g.IdMovimiento = p.IdMovimientoOrigen
        WHERE p.Origen IN ('BNA', 'Galicia')
        """, ())
    assert pagos == [{"IdPago": 3, "Origen": "BNA", "contacto": 503}]
    assert all(pago["contacto"] in permitidos for pago in pagos)


def test_ramas_nuevas_solo_tocan_contactos_de_tarjeta_salvo_uatre(consulta_vista_cuenta):
    """FR-005: las ramas nuevas no suman filas a contactos que no son tarjetas, salvo UATRE (pago de la billetera del 04/09/2024)."""
    anteriores = [r["IdContactoAnterior"] for r in consulta_vista_cuenta(
        "SELECT IdContactoAnterior FROM dbo.TarjetasContacto WHERE IdContactoAnterior IS NOT NULL", ())]
    permitidos = set(CONTACTOS_TARJETA) | set(anteriores) | {UATRE, BIDCOM}
    marcas = ",".join("?" * len(ORIGENES_NUEVOS))
    filas = consulta_vista_cuenta(
        f"SELECT IdContacto, Origen, IdOrigen, Deuda, Credito "
        f"FROM dbo.vw_MovimientosCuenta_Base WHERE Origen IN ({marcas})", ORIGENES_NUEVOS)
    assert all(fila["IdContacto"] in permitidos for fila in filas)
    assert sorted((f["IdContacto"], f["Origen"], f["IdOrigen"], f["Deuda"], f["Credito"]) for f in filas) == sorted([
        (315, "Mercado Pago", 1, 0, 20),
        (373, "Tarjeta consumo", 11, 100, 0), (373, "Tarjeta consumo", 12, 0, 10),
        (373, "Tarjeta cargo", 101, 5, 0), (373, "Tarjeta devolución", 1, 10, 0),
        (373, "Tarjeta pago", 1, 0, 40),
        (503, "Tarjeta consumo", 21, 90, 0), (503, "Tarjeta cargo", 201, 5, 0),
        (503, "Tarjeta pago", 2, 0, 40),
    ])


def test_saldo_de_tarjeta_coincide_con_su_pendiente_neto(consulta_vista_cuenta, monkeypatch):
    """FR-009: el saldo de la cuenta coincide con el pendiente neto del módulo de tarjetas (< $1) salvo los casos que el control señala."""
    monkeypatch.setattr(compensaciones, "fetch_all", consulta_vista_cuenta)
    fila, = consulta_vista_cuenta(
        "SELECT SUM(Credito - Deuda) AS saldo FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto = ?",
        (503,),
    )
    pendiente = sum(v["saldoPendiente"] for v in compensaciones.get_compensaciones(2).values())
    assert -fila["saldo"] == pendiente == 45


def test_flujo_de_caja_solo_lee_movimientos_bancarios_y_filtra_la_vista_por_compras():
    """FR-017: el flujo de caja real no consulta_vista_cuenta las ramas nuevas de la vista."""
    for archivo in FLUJO_CAJA.glob("*.py"):
        texto = archivo.read_text(encoding="utf-8")
        for rama in ORIGENES_NUEVOS:
            assert rama not in texto, (archivo.name, rama)
        for linea in texto.splitlines():
            if "vw_MovimientosCuenta_Base" in linea:
                # la única consulta_vista_cuenta existente se acota por origen 'Compras'
                contexto = texto[texto.index(linea): texto.index(linea) + 250]
                assert "Origen = 'Compras'" in contexto, (archivo.name, linea.strip())


@pytest.mark.skip(reason="control de una sola vez de la migración 034 (sept. 2026): desde entonces se cargaron extractos, "
                         "Mercado Libre y conciliaciones que cambian el flujo real a propósito; la instantánea ya no aplica")
def test_totales_mensuales_del_flujo_de_caja_son_identicos_a_la_instantanea_previa():
    """SC-007."""
    from scripts.vista_tarjeta_cuenta_corriente import _flujo_mensual

    previa = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["flujo"]
    assert _flujo_mensual() == previa
