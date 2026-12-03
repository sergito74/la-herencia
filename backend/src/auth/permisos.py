"""052 FR-017 / T049: permisos por área para los roles de carga de campo.

`Administrador` y `Lectura` no se tocan (Lectura sigue sin poder escribir; eso lo resuelve el middleware).
`Campo` (Sierra) y `Veterinario` solo ven y cargan su área. La lista es fija en el código: nunca sale de datos
del usuario. Las rutas de sesión (`/api/auth/*`) quedan siempre permitidas para poder entrar y salir.
"""

from __future__ import annotations

_COMUNES = ("/api/auth/",)

# rol -> (prefijos que puede leer, prefijos donde puede escribir)
_AREAS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "Campo": (
        ("/api/ganaderia/", "/api/stock/"),
        ("/api/ganaderia/sanidad/", "/api/ganaderia/recuentos", "/api/ganaderia/agenda",
         "/api/stock/existencias/recuento/carga/"),
    ),
    "Veterinario": (
        ("/api/ganaderia/sanidad/", "/api/ganaderia/agenda", "/api/ganaderia/categorias",
         "/api/ganaderia/establecimientos"),
        # 053: el veterinario valida el contenido sanitario de la agenda (prevista → validada); el detalle
        # de qué transición puede hacer cada rol lo decide la ruta `/agenda/{id}/estado`, no el middleware.
        ("/api/ganaderia/sanidad/", "/api/ganaderia/agenda"),
    ),
}

ROLES_DE_AREA = frozenset(_AREAS)


def permitido(rol: str | None, metodo_escritura: bool, ruta: str) -> bool:
    """True si el rol puede usar la ruta. Roles fuera de `_AREAS` no se restringen acá."""
    if rol not in _AREAS:
        return True
    if ruta.startswith(_COMUNES):
        return True
    lectura, escritura = _AREAS[rol]
    return ruta.startswith(escritura if metodo_escritura else lectura + escritura)
