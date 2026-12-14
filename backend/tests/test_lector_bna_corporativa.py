from datetime import datetime
from decimal import Decimal

from src.features.documentos_nuevos.lectores import bna_corporativa, resumen_tarjeta

TEXTO = """GIAMIGLI DE BOLIVAR S
Corp Naci�n Cr�dito
Numero de Cuenta: 0004363327
Numero de Liquidacion: 0012875628
Estado de Cuenta al: 07/05/2025 Saldo Actual: $ 330.064,40 U$S 0,00
Vencimiento Actual: 20/05/2025 Pago Minimo: $ 330.064,40
SALDO ANTERIOR 74.031,24 0,00
21/04/2025 SU PAGO 74.031,24-
SALDO PENDIENTE 0,00 0,00
TOTAL CONSUMOS DEL MES 321.673,59 0,00
COMISI�N ADMINIST. DE CUENTA 3.700,00
IMPUESTO SELLOS 3.913,81
IMPORTE IVA 21,00% IMPONIBLE 3.700, 0 0 777,00
SALDO ACTUAL 330.064,40 0,00
FECHA OPER. COMERCIO CUP�N
Total Titular: GIAMIGLI DE BOLIVAR S 0,00 0,00
15/04/2025 COTO DIGITAL SUCURSAL 3030 000000013030 180.078,56
16/04/2025 COTO DIGITAL SUCURSAL 2922 000000012922 4.469,79
20/04/2025 MERPAGO*CONTROLREMOTO 1067 01/03 508043321067 11.556,00
24/04/2025 MERPAGO*APPYPFCOMB 4183 508681694183 56.900,15
19/03/2025 COTO DIGITAL SUCURSAL 2403 2/3 66.785,39
Capital: 66.785,39 TNA: Int.Cuo: 0,00
20/03/2025 COTO DIGITAL SUCURSAL 2482 2/3 1.883,70
Capital: 1.883,69 TNA: Int.Cuo: 0,00
Total Tarjeta: GIAMBERARDINI SERGIO G 321.673,59 0,00
"""


def test_lee_resumen_y_cierra_al_centavo():
    assert resumen_tarjeta.lector_de(TEXTO) is bna_corporativa
    r = bna_corporativa.leer(TEXTO)
    assert r["codigo"] == "12875628"
    assert (r["cierre"], r["vencimiento"]) == (datetime(2025, 5, 7), datetime(2025, 5, 20))
    assert [l["detalle"] for l in r["lineas"]] == [
        "COTO DIGITAL SUCURSAL", "COTO DIGITAL SUCURSAL", "MERPAGO*CONTROLREMOTO 01/03", "MERPAGO*APPYPFCOMB",
        "COTO DIGITAL SUCURSAL 2/3", "COTO DIGITAL SUCURSAL 2/3"]
    assert r["cargos"]["IVA21"] == Decimal("777.00")
    assert bna_corporativa.total_calculado(r) == r["totalPagar"] == Decimal("330064.40")


def test_contactos_solo_de_comercios_confirmados():
    assert bna_corporativa.contacto_de("COTO DIGITAL SUCURSAL 2/3") == 465
    assert bna_corporativa.contacto_de("MERPAGO*CONTROLREMOTO 01/03") == 591
    assert bna_corporativa.contacto_de("MERPAGO*APPYPFCOMB") is None  # tuvo dos contactos distintos
    assert bna_corporativa.contacto_de("MERPAGO*MERCADOLIBRE") is None


def test_consumo_ilegible_no_cierra():
    r = bna_corporativa.leer(TEXTO.replace("24/04/2025 MERPAGO*APPYPFCOMB 4183", "24/04/2025 MERPAGO*APPYPFCOMB"))
    assert bna_corporativa.total_calculado(r) != r["totalPagar"]


def test_saldo_en_dolares_no_se_lee():
    assert bna_corporativa.leer(TEXTO.replace("SALDO ACTUAL 330.064,40 0,00", "SALDO ACTUAL 330.064,40 10,00")) is None
