"""056 T013: textos de negocio para la lista de pagos aplicados automáticamente. Nunca ids ni códigos internos
(premisa 27/10: nada interno en pantalla). Importes en formato es-AR ($ 1.234,56 / us$ 1.234,56)."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

EVENTOS = {
    "conciliar-renglon": "Débito conciliado en el banco",
    "desconciliar-renglon": "Débito desconciliado en el banco",
    "pagar-resumen": "Pago de resumen de tarjeta",
    "emitir-orden": "Orden de pago emitida",
    "anular-orden": "Orden de pago anulada",
    "echeq-acreditado": "eCheq debitado en el banco",
    "vincular-linea-tarjeta": "Consumo de tarjeta vinculado a su factura",
    "historico": "Reproceso de lo histórico",
}
BANCOS = {"galicia": "Galicia", "bna": "Banco Nación", "mercado-libre": "Mercado Libre", "efectivo": "Caja"}


def importe(v, moneda: str = "Pesos") -> str:
    d = Decimal(str(v or 0)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    entero, dec = f"{abs(d):.2f}".split(".")
    miles = f"{int(entero):,}".replace(",", ".")
    signo = "-" if d < 0 else ""
    return f"{signo}{'us$' if moneda == 'Dolares' else '$'} {miles},{dec}"


def fecha(v: date | None) -> str:
    return v.strftime("%d/%m/%Y") if v else ""


def evento_texto(evento: str, medio: str | None = None, fecha_mov: date | None = None) -> str:
    base = EVENTOS.get(evento, "Movimiento")
    banco = BANCOS.get(medio or "", "")
    return f"{base}{' ' + banco if banco else ''}{' del ' + fecha(fecha_mov) if fecha_mov else ''}"


def efecto_texto(tabla: str, accion: str, *, proveedor: str | None, documento: str | None, monto, moneda: str = "Pesos",
                 estado_nuevo: str | None = None) -> str:
    quien = proveedor or "proveedor sin identificar"
    if tabla == "AplicacionesPago":
        verbo = "imputado a" if accion == "crear" else "desimputado de"
        return f"Pago de {importe(monto, moneda)} {verbo} la factura {documento or ''} de {quien}".replace("  ", " ")
    if tabla == "propuesta:AplicacionesPago":
        return f"Propuesta: imputar {importe(monto, moneda)} a la factura {documento or ''} de {quien}".replace("  ", " ")
    if tabla == "OrdenesPago_MediosMovimientos":
        return f"Medio de pago de {importe(monto, moneda)} de la orden de {quien} acreditado en el banco"
    if tabla == "OrdenesPago":
        return f"Orden de pago de {quien} {('pagada' if estado_nuevo == 'Pagada' else 'vuelve a emitida')}"
    if tabla == "Tarjetas_Resumenes_Pagos":
        return f"Resumen de tarjeta pagado por {importe(monto, moneda)}"
    return f"Cambio en {quien}"
