"""050 (17/11/2026) / 01/12/2026: remitos de Bayá Casal pendientes de facturar. Carga los que faltan en Remitos y guarda
el precio en US$ y el TC de cada renglón sin factura (dbo.RemitoValorProveedor) para valorizarlo hasta que llegue la
factura. La lógica vive en src/features/boveda/remitos_baya.py (la usa también la bóveda en cada pasada).
Solo lectura en el portal (autorización permanente del 20/10/2026, portal 5). Re-corrible.
Uso (desde backend/): python -m scripts.baya_valor_remitos_050 [--sin-portal <merpenfac.json>]
"""
from __future__ import annotations

import json
import sys

from src.db.connection import fetch_all
from src.features.boveda import remitos_baya

PORTAL = 5


def sincronizar_desde_portal() -> dict:
    from playwright.sync_api import sync_playwright

    from src.features.boveda import repository, servicio
    from src.features.boveda.conectores.baya_casal import ConectorBayaCasal

    if repository.autorizacion_vigente(PORTAL) is None:
        raise SystemExit("Sin autorización vigente para Bayá Casal.")
    cred = servicio.credencial_de(fetch_all("SELECT IdCredencial AS c FROM dbo.Portales WHERE IdPortal = ?", (PORTAL,))[0]["c"])
    with sync_playwright() as pw:
        conector = ConectorBayaCasal()
        s = conector.ingresar(pw, cred)
        try:
            return conector.sincronizar_remitos(s, PORTAL)
        finally:
            conector.cerrar(s)


def main() -> dict:
    if "--sin-portal" in sys.argv:
        filas = json.load(open(sys.argv[sys.argv.index("--sin-portal") + 1], encoding="utf-8"))
        return remitos_baya.sincronizar(remitos_baya.filas_a_renglones(filas), PORTAL)
    return sincronizar_desde_portal()


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=1, default=str))
