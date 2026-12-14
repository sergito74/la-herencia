"""La póliza de Sancor va en el mismo PDF que la factura de su endoso (renovación), no en las mensuales."""
from src.features.boveda.conectores.sancor import _ENDOSO_FACTURA, _ENDOSO_POLIZA

RENGLON_AGOSTO = "Ramo/Producto Póliza N° Referencia N° Endoso N° Vigencia\n1730/166 1302295 618733 413 01/09/2026 01/10/2026\n"
RENGLON_DICIEMBRE = "1730/166 1302295 618733 421 01/01/2027 01/02/2027"
POLIZA = "Ref: 618733 Póliza nro. 1302295\nRenovación\nNro. de endoso: 413\nTomador"


def test_endoso_de_la_poliza_coincide_solo_con_la_factura_de_renovacion():
    poliza = ("618733", _ENDOSO_POLIZA.search(POLIZA).group(1))
    assert _ENDOSO_FACTURA.search(RENGLON_AGOSTO).groups() == poliza
    assert _ENDOSO_FACTURA.search(RENGLON_DICIEMBRE).groups() != poliza


def test_ramo_de_tres_digitos_accidentes_personales():
    assert _ENDOSO_FACTURA.search("600/21 13500137 2409457 389 02/08/2026 02/09/2026").groups() == ("2409457", "389")
