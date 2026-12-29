"use client";

import { formatFecha } from "@/lib/format";
import type { TareaAgenda } from "@/services/ganaderiaApi";

import { BadgeEstado } from "./BadgeEstado";

const RECORRIDOS: Record<string, string> = {
  trabajo: "Trabajo veterinario",
  destete: "Destete",
  aplicacion: "Aplicación",
  campania: "Campaña",
};

/** 053 FR-014: tarjeta de una tarea de agenda (lenguaje de negocio, sin ids ni términos internos). */
export function TarjetaTarea({ tarea, onAbrir }: { tarea: TareaAgenda; onAbrir: (t: TareaAgenda) => void }) {
  const recorrido = tarea.subtipoTrabajo
    ? `${RECORRIDOS[tarea.tipoRecorrido]} · ${tarea.subtipoTrabajo === "RevisiónToros" ? "Revisación de toros" : tarea.subtipoTrabajo}`
    : RECORRIDOS[tarea.tipoRecorrido] ?? tarea.tipoRecorrido;

  return (
    <button
      type="button"
      onClick={() => onAbrir(tarea)}
      className={`w-full space-y-2 rounded-md border p-3 text-left transition hover:border-finance ${
        tarea.atrasada && tarea.estado !== "hecha" ? "border-status-danger" : "border-border"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-medium">{tarea.titulo}</p>
          <p className="text-xs text-ink-secondary">{recorrido}</p>
        </div>
        <BadgeEstado estado={tarea.estado} atrasada={tarea.atrasada} />
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-ink-secondary">
        <div><dt className="inline font-medium">Fecha: </dt>
          <dd className="inline">{tarea.fechaProgramada ? formatFecha(tarea.fechaProgramada) : "Sin fecha"}</dd></div>
        <div><dt className="inline font-medium">Responsable: </dt>
          <dd className="inline">{tarea.responsable}</dd></div>
        <div><dt className="inline font-medium">Hacienda: </dt>
          <dd className="inline">{tarea.dueno ?? (tarea.alcance === "propia" ? "La Herencia" : "Terceros")}</dd></div>
        {tarea.cabezas != null && (
          <div><dt className="inline font-medium">Cabezas: </dt>
            <dd className="inline">{tarea.cabezas}</dd></div>
        )}
      </dl>
      {tarea.identificarAntesDe && tarea.estado !== "hecha" && (
        <p className="text-xs font-medium">Identificar y registrar en SIGSA a más tardar el {formatFecha(tarea.identificarAntesDe)}</p>
      )}
      {tarea.enlace && (
        <p className="text-xs text-status-success">
          Enlazada a Sanidad{tarea.enlace.detalle ? ` · ${tarea.enlace.detalle}` : ""}
        </p>
      )}
    </button>
  );
}
