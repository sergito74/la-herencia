"""CLI de carga reproducible del catálogo sanitario y plantilla versionada 2027 (TB06).

Simula por defecto (cero escrituras): informa qué se crearía, qué se reutilizaría,
qué tiene conflictos y qué queda pendiente («A confirmar» / «Por ubicar»).
Con `--aplicar` toma un respaldo verificado `_backup()` y ejecuta la carga atómica
(deja la plantilla en estado `borrador`, sin publicarla ni generar tareas reales).

Uso (desde backend/):
    python -m scripts.ganaderia_cargar_plan_2027 [--aplicar] [--con-iatf-vacas]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from src.features.ganaderia.carga_plan_2027 import (  # noqa: E402
    aplicar_carga_plan_2027,
    simular_carga_plan_2027,
)


def main() -> None:
    aplicar = "--aplicar" in sys.argv
    con_iatf_vacas = "--con-iatf-vacas" in sys.argv
    sim = simular_carga_plan_2027(incluir_iatf_vacas=con_iatf_vacas)
    print("=== SIMULACIÓN CARGA PLAN SANITARIO 2027 ===")
    print(json.dumps(sim["resumen"], ensure_ascii=False, indent=2))
    if sim["conflictos"]:
        print("CONFLICTOS:", json.dumps(sim["conflictos"], ensure_ascii=False, indent=2))
    if sim["pendientes"]:
        print(f"PENDIENTES ({len(sim['pendientes'])}):")
        for p in sim["pendientes"]:
            print(f"  - [{p['tipo']}] {p.get('nombre') or p.get('titulo') or p.get('clave')}: {p['motivo']}")
    if not aplicar:
        print("Modo simulación (sin escrituras). Usar --aplicar solo con autorización.")
        return
    ruta = _backup()
    print(f"BACKUP_VERIFICADO={ruta}")
    res = aplicar_carga_plan_2027("sergio", incluir_iatf_vacas=con_iatf_vacas)
    print("=== RESULTADO APLICACIÓN (PLANTILLA EN BORRADOR) ===")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
