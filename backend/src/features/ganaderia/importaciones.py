"""052 FR-026 (T048): importaciones de Ganadería sin duplicados y con fundamento por fila.

- Huella SHA-256 de los bytes: el mismo archivo, aunque se renombre, se reconoce.
- `buscar_original` se llama DENTRO de la transacción con bloqueo (FR-024); si la importación ya existe, se
  devuelve su respuesta original con `reprocesado: True` y no se escribe nada.
- Cada fila termina con un estado (`nueva`, `existente`, `incompleta`) y su fundamento.
- `emparejar` empareja uno a uno: dos filas iguales contra una existente → una existente y una nueva.
- La vista previa usa las mismas funciones sin grabar, así sus conteos son los de la confirmación.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable, Hashable

from src.db.connection import fetch_one

TIPOS = ("Precios", "Acta", "Sangrado", "Tacto", "Plan")


def huella(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def emparejar(filas: list[dict], existentes: list[dict], clave: Callable[[dict], Hashable | None]) -> list[dict]:
    """Estado y fundamento por fila. `clave` devuelve None si a la fila le falta un dato obligatorio."""
    disponibles = Counter(k for k in (clave(e) for e in existentes) if k is not None)
    salida = []
    for i, f in enumerate(filas, start=1):
        k = clave(f)
        if k is None:
            salida.append({**f, "fila": i, "estado": "incompleta", "fundamento": "Falta un dato obligatorio o la fecha no es válida"})
        elif disponibles[k] > 0:
            disponibles[k] -= 1
            salida.append({**f, "fila": i, "estado": "existente", "fundamento": "Ya estaba cargada con los mismos datos"})
        else:
            salida.append({**f, "fila": i, "estado": "nueva", "fundamento": "No había una carga igual"})
    return salida


def conteos(filas: list[dict]) -> dict:
    c = Counter(f["estado"] for f in filas)
    return {"nuevos": c["nueva"], "existentes": c["existente"], "incompletos": c["incompleta"], "total": len(filas)}


def buscar_original(tipo: str, hash_: str) -> dict | None:
    """Respuesta original de una importación ya confirmada (usar dentro de la transacción con bloqueo)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de importación desconocido: {tipo}")
    fila = fetch_one("SELECT IdImportacion AS id, Respuesta AS respuesta FROM dbo.GanImportacion WHERE Tipo = ? AND Huella = ?",
                     (tipo, hash_))
    if fila is None:
        return None
    return {**json.loads(fila["respuesta"]), "idImportacion": fila["id"], "reprocesado": True}


def statement_registro(tipo: str, hash_: str, nombre: str | None, filas: list[dict], respuesta: dict, usuario: str | None):
    """INSERT de la importación para `execute_write_transaction` (misma transacción que las filas)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de importación desconocido: {tipo}")
    c = conteos(filas)
    fundamentos = [{"fila": f["fila"], "estado": f["estado"], "fundamento": f["fundamento"]} for f in filas]
    return (
        "INSERT INTO dbo.GanImportacion (Tipo, Huella, NombreArchivo, Nuevos, Existentes, Incompletos, Fundamentos, "
        "Respuesta, Usuario) OUTPUT INSERTED.IdImportacion VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (tipo, hash_, nombre, c["nuevos"], c["existentes"], c["incompletos"],
         json.dumps(fundamentos, ensure_ascii=False), json.dumps(respuesta, ensure_ascii=False, default=str), usuario),
    )
