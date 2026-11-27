"""052 T049: agrega los roles `Campo` y `Veterinario` a dbo.AuthRoles. Idempotente; no crea usuarios
(el de Sierra se da de alta en T084; el veterinario queda sin usuario activo, Sergio 27/11/2026).
Simula por defecto. Uso (desde backend/): python -m scripts.auth_roles_campo_20261127 [--aplicar]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db.connection import execute_write, fetch_all  # noqa: E402

ROLES = ("Campo", "Veterinario")


def faltantes() -> list[str]:
    existentes = {r["Nombre"] for r in fetch_all("SELECT Nombre FROM dbo.AuthRoles")}
    return [r for r in ROLES if r not in existentes]


def main() -> None:
    falta = faltantes()
    print(f"Roles a agregar: {falta or 'ninguno'}")
    if "--aplicar" not in sys.argv:
        print("Simulación (usar --aplicar)")
        return
    for rol in falta:
        execute_write("INSERT INTO dbo.AuthRoles (Nombre) VALUES (?)", (rol,))
    print("Roles:", [r["Nombre"] for r in fetch_all("SELECT Nombre FROM dbo.AuthRoles ORDER BY IdRol")])


if __name__ == "__main__":
    main()
