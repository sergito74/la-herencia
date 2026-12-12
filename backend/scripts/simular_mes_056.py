"""056 T036: corrida de un mes completo en modo solo-mostrar (no escribe nada).

Para cada débito del mes en Galicia, Banco Nación y Mercado Libre evalúa qué haría la integración al conciliarlo,
con el estado actual de la base, y mide el tiempo por extracto (banco-mes).

Uso (desde backend/):  python -m scripts.simular_mes_056 2026-10 2026-12 [salida.json]
"""
from __future__ import annotations

import json
import sys


from src.features.integracion_pagos.historico import planificar as correr  # noqa: E402

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.endswith(".json")]
    out = correr(args[0] if args else "2026-11", args[1] if len(args) > 1 else None)
    destino = next((a for a in sys.argv[1:] if a.endswith(".json")), None)
    texto = json.dumps(out, ensure_ascii=False, indent=1, default=str)
    if destino:
        open(destino, "w", encoding="utf-8").write(texto)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(texto)
