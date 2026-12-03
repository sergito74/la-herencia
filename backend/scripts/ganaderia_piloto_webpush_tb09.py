"""053 Tablero de Sanidad · TB09: preparación reversible de un único aviso sintético
para el piloto real de Web Push en el celular de Sergio.

- Simula por defecto (sin flags no modifica nada ni envía notificaciones).
- `--generar-claves`: crea el par de claves VAPID fuera de Git (`%LOCALAPPDATA%\\LaHerencia\\webpush_vapid.json`)
  sin sobrescribir si ya existe (salvo `--forzar`) y sin imprimir la clave privada.
- `--preparar`: crea exactamente UNA tarea sintética de campaña con ventana oficial abierta hoy y sin
  fecha programada (`Piloto aviso celular TB09 (sintético)`), lo que proyecta exactamente UN aviso
  `ventana-sin-fecha` dirigido a Sergio en `tablero.tablero(...)` sin tocar stock ni productos del 052.
  El despacho lo realiza el circuito normal (`notificaciones.ciclo_despacho_push`), nunca un endpoint
  de diagnóstico.
- `--limpiar`: anula la tarea sintética del piloto dejando la base limpia.

NO aplicar en `WC` sin autorización explícita de Sergio.
Uso (desde backend/):
    python -m scripts.ganaderia_piloto_webpush_tb09 [--generar-claves | --preparar | --limpiar]
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db.connection import execute_write, fetch_one  # noqa: E402
from src.features.ganaderia import agenda, webpush  # noqa: E402

TITULO_PILOTO = "Piloto aviso celular TB09 (sintético)"


def preparar_aviso_piloto(*, hoy: date | None = None, id_establecimiento: int = 1, usuario: str = "sergio") -> dict:
    """Crea (de forma idempotente) exactamente 1 tarea sintética que genera 1 aviso para Sergio en el Tablero."""
    ref = hoy or date.today()
    existente = fetch_one(
        "SELECT IdTarea AS idTarea, Titulo AS titulo FROM dbo.GanTarea "
        "WHERE Titulo = ? AND Anulado = 0",
        (TITULO_PILOTO,),
    )
    if existente is not None:
        return {"idTarea": int(existente["idTarea"]), "titulo": existente["titulo"], "creada": False}

    id_tarea = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": TITULO_PILOTO,
            "alcance": "propia",
            "establecimiento": id_establecimiento,
            "cabezas": 1,
            "ejercicio": ref.year,
            "fechaProgramada": None,
            "ventanaOficialDesde": ref.isoformat(),
            "ventanaOficialHasta": (ref + timedelta(days=10)).isoformat(),
            "responsable": "Sergio",
            "nota": "Aviso sintético único para prueba real de notificación push en el celular (TB09).",
        },
        usuario,
    )
    return {"idTarea": id_tarea, "titulo": TITULO_PILOTO, "creada": True}


def limpiar_aviso_piloto(*, usuario: str = "sergio") -> dict:
    """Anula la tarea sintética del piloto TB09 dejando la base limpia."""
    existente = fetch_one(
        "SELECT IdTarea AS idTarea FROM dbo.GanTarea WHERE Titulo = ? AND Anulado = 0",
        (TITULO_PILOTO,),
    )
    if existente is None:
        return {"anuladas": 0}
    id_t = int(existente["idTarea"])
    agenda.anular_tarea(id_t, "Fin de piloto Web Push TB09", usuario)
    existe_env = fetch_one("SELECT OBJECT_ID('dbo.GanNotificacionEnvio') AS obj")
    if existe_env and existe_env["obj"] is not None:
        execute_write(
            "UPDATE dbo.GanNotificacionEnvio SET Anulado = 1, MotivoAnulacion = N'Fin piloto TB09', "
            "FechaAnulacion = SYSDATETIME() WHERE IdTarea = ? AND Anulado = 0",
            (id_t,),
        )
    return {"anuladas": 1, "idTarea": id_t}


def main() -> None:
    generar = "--generar-claves" in sys.argv
    preparar = "--preparar" in sys.argv
    limpiar = "--limpiar" in sys.argv
    forzar = "--forzar" in sys.argv

    if generar:
        ruta = webpush.guardar_claves_vapid_local(forzar=forzar)
        print(f"VAPID_CONFIG_LISTA={ruta}")
        return
    if preparar and limpiar:
        raise SystemExit("Usá solo uno: --preparar o --limpiar.")
    if not preparar and not limpiar:
        cfg = webpush.config_vapid()
        print(f"VAPID configurado: {'SI' if cfg else 'NO'} (ruta local: {webpush.ruta_archivo_vapid()})")
        print("Simulación (usar --generar-claves, --preparar o --limpiar)")
        return
    if preparar:
        res = preparar_aviso_piloto()
        print(f"PILOTO_PREPARADO={res}")
    else:
        res = limpiar_aviso_piloto()
        print(f"PILOTO_LIMPIADO={res}")


if __name__ == "__main__":
    main()
