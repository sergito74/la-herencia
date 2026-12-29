"use client";

import { useState } from "react";

import { ApiError } from "@/services/apiClient";
import { guardarEjecucionCultivos, type OrdenDetalle } from "@/services/ordenesApi";
import { formatCantidad, formatFecha } from "@/lib/format";
import { CultivoChip } from "@/components/cultivos/CultivoChip";
import { useToast } from "@/components/ui/Toast";

/** 055 (11/12/2026): cada cultivo de la orden se ejecuta por separado, con su fecha (ej. soja y maíz sembrados,
 * sorgo pendiente). Muestra también la superficie sembrada según las facturas vinculadas (solo informativa). */
export function EjecucionCultivosPanel({ orden, onGuardada }: { orden: OrdenDetalle; onGuardada: () => void }) {
  const { showToast } = useToast();
  const hoy = new Date().toISOString().slice(0, 10);
  const [fechas, setFechas] = useState<Record<string, string>>({});
  const [guardando, setGuardando] = useState(false);
  const filas = orden.ejecucionPorCultivo;
  if (filas.length === 0) return null;
  const clave = (c: { idCultivo: number; idCampania: number }) => `${c.idCultivo}-${c.idCampania}`;
  const hayFacturada = filas.some((c) => c.superficieFacturada != null);
  const anulada = orden.estado === "Anulada";

  async function guardar(cultivos: { idCultivo: number; idCampania: number; fechaEjecucion: string | null }[], ok: string) {
    setGuardando(true);
    try {
      await guardarEjecucionCultivos(orden.idOrden, cultivos);
      showToast(ok, "success");
      setFechas({});
      onGuardada();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "No se pudo guardar la ejecución.", "danger");
    } finally {
      setGuardando(false);
    }
  }

  return (
    <section className="mt-3 rounded border border-border">
      <h2 className="border-b border-border bg-surface-sunken/50 px-3 py-1.5 text-sm font-semibold uppercase tracking-wide text-ink-secondary">
        Ejecución por cultivo
      </h2>
      <table className="w-full text-sm">
        <thead className="text-xs text-ink-secondary">
          <tr className="border-b border-border">
            <th className="px-3 py-1 text-left font-normal">Cultivo</th>
            <th className="px-3 py-1 text-left font-normal">Lotes</th>
            <th className="px-3 py-1 text-right font-normal">Planificada</th>
            {hayFacturada && <th className="px-3 py-1 text-right font-normal">Sembrada según factura</th>}
            <th className="px-3 py-1 text-left font-normal">Ejecución</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((c) => {
            const k = clave(c);
            const fecha = fechas[k] ?? hoy;
            return (
              <tr key={k} className="border-b border-border last:border-b-0">
                <td className="px-3 py-1"><CultivoChip cultivo={c.cultivo ?? ""} /> <span className="text-xs text-ink-secondary">{c.campania}</span></td>
                <td className="px-3 py-1 text-ink-secondary">{c.lotes.join(", ")}</td>
                <td className="px-3 py-1 text-right font-data">{formatCantidad(c.hectareasPlanificadas)} ha</td>
                {hayFacturada && (
                  <td className="px-3 py-1 text-right font-data">{c.superficieFacturada != null ? `${formatCantidad(c.superficieFacturada)} ha` : "—"}</td>
                )}
                <td className="px-3 py-1">
                  {c.fechaEjecucion ? (
                    <span className="inline-flex items-center gap-2">
                      <span className="text-status-success">Ejecutada {formatFecha(c.fechaEjecucion)}</span>
                      {!anulada && (
                        <button type="button" disabled={guardando} className="text-xs text-finance underline disabled:opacity-50"
                          onClick={() => guardar([{ idCultivo: c.idCultivo, idCampania: c.idCampania, fechaEjecucion: null }], `${c.cultivo}: vuelve a pendiente.`)}>
                          Deshacer
                        </button>
                      )}
                    </span>
                  ) : anulada ? (
                    <span className="text-ink-secondary">—</span>
                  ) : (
                    <span className="inline-flex items-center gap-2">
                      <span className="text-status-warning">Pendiente</span>
                      <input type="date" max={hoy} className="rounded-md border border-border px-2 py-0.5" value={fecha}
                        onChange={(e) => setFechas((f) => ({ ...f, [k]: e.target.value }))} />
                      <button type="button" disabled={guardando || !fecha}
                        className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-7 px-2.5 text-xs"
                        onClick={() => guardar([{ idCultivo: c.idCultivo, idCampania: c.idCampania, fechaEjecucion: fecha }], `${c.cultivo}: marcado como ejecutado.`)}>
                        Marcar ejecutado
                      </button>
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
