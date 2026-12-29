"use client";

import { Fragment, useMemo } from "react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatMonto } from "@/lib/format";
import type { Simulacion } from "@/services/simuladorApi";

import { ACTIVIDADES, celdas, columnas, filas, saldoColumna, type Celda, type Columna, type Moneda, type VerPor } from "./datos";

export interface CeldaElegida { columna: Columna; actividad: string; rubro: string; celda: Celda }

const ESTADO_CELDA = { ok: "", colchon: "bg-status-warning-bg text-status-warning", cero: "bg-status-danger-bg text-status-danger" };

/** Planilla del flujo: rubros en filas, períodos en columnas, fila Saldo fija al pie. */
export function PlanillaFlujo({ sim, moneda, verPor, abiertas, onAbrir, onCelda }: {
  sim: Simulacion; moneda: Moneda; verPor: VerPor; abiertas: Set<string>;
  onAbrir: (campania: string) => void; onCelda: (c: CeldaElegida) => void;
}) {
  const cols = useMemo(() => columnas(sim, verPor, abiertas), [sim, verPor, abiertas]);
  const rows = useMemo(() => filas(sim), [sim]);
  const indice = useMemo(() => celdas(sim, cols, moneda), [sim, cols, moneda]);
  const iHoy = cols.findIndex((c) => !c.real);
  const grupos = [...new Set(rows.map((r) => r.actividad))];
  const unidad = moneda === "USD" ? "us$" : "$";

  return (
    <div className="max-h-[70vh] overflow-auto rounded border border-border">
      <table className="min-w-full border-separate border-spacing-0 text-sm">
        <caption className="sr-only">Flujo de caja por rubro y período, en {unidad}</caption>
        <thead className="sticky top-0 z-20 bg-surface-sunken">
          <tr>
            <th scope="col" className="sticky left-0 z-30 min-w-56 border-b border-border bg-surface-sunken px-3 py-1.5 text-left font-medium">Rubro ({unidad})</th>
            {cols.map((c, i) => (
              <th key={c.clave} scope="col"
                className={`whitespace-nowrap border-b border-border px-3 py-1.5 text-right font-medium ${i === iHoy ? "border-l-2 border-l-ink-secondary" : ""} ${c.real ? "" : "text-finance"}`}>
                {c.plegada ? (
                  <button type="button" className="underline decoration-dotted hover:text-ink-primary" title="Ver por mes" onClick={() => onAbrir(c.campania)}>{c.titulo} ▸</button>
                ) : c.titulo}
                <div className="text-[11px] font-normal text-ink-secondary">{c.real ? "Real" : i === iHoy ? "Hoy →" : ""}</div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {grupos.map((g) => (
            <Fragment key={g}>
              <tr>
                <th scope="rowgroup" colSpan={cols.length + 1} className="sticky left-0 bg-surface px-3 pb-1 pt-3 text-left text-xs font-semibold uppercase tracking-wide text-ink-secondary">
                  {ACTIVIDADES[g] ?? g}
                </th>
              </tr>
              {rows.filter((r) => r.actividad === g).map((r) => (
                <tr key={`${r.actividad}|${r.rubro}`} className="hover:bg-surface-sunken/60">
                  <th scope="row" className="sticky left-0 z-10 bg-surface px-3 py-1 text-left font-normal">{r.rubro}</th>
                  {cols.map((c, i) => {
                    const celda = indice.get(`${c.clave}|${r.actividad}|${r.rubro}`);
                    const supuesta = celda && !celda.reales.length && celda.lineas.every((l) => l.capa === "S");
                    return (
                      <td key={c.clave} className={`whitespace-nowrap px-3 py-1 text-right tabular-nums ${i === iHoy ? "border-l-2 border-l-ink-secondary" : ""}`}>
                        {celda && Math.abs(celda.valor) >= 0.005 ? (
                          <button type="button" onClick={() => onCelda({ columna: c, actividad: r.actividad, rubro: r.rubro, celda })}
                            title={c.real ? "Real" : supuesta ? "Supuesto" : "Comprometido"}
                            className={`rounded px-1 hover:bg-finance-light focus:outline-none focus:ring-2 focus:ring-finance ${c.real ? "text-ink-primary" : supuesta ? "italic text-ink-secondary" : "text-finance"}`}>
                            {formatMonto(celda.valor)}
                            {celda.aCompletar && <span className="ml-1 align-middle"><StatusBadge label="A completar" tone="warning" icono /></span>}
                          </button>
                        ) : <span className="text-ink-muted">—</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </Fragment>
          ))}
        </tbody>
        <tfoot className="sticky bottom-0 z-20">
          <tr>
            <th scope="row" className="sticky left-0 z-30 border-t-2 border-border-strong bg-surface-sunken px-3 py-1.5 text-left font-semibold">Saldo</th>
            {cols.map((c, i) => {
              const s = saldoColumna(sim, c, moneda);
              return (
                <td key={c.clave} className={`whitespace-nowrap border-t-2 border-border-strong bg-surface-sunken px-3 py-1.5 text-right font-semibold tabular-nums ${i === iHoy ? "border-l-2 border-l-ink-secondary" : ""} ${s ? ESTADO_CELDA[s.estado] : ""}`}
                  title={s?.estado === "cero" ? "Sin caja" : s?.estado === "colchon" ? "Bajo colchón" : undefined}>
                  {s ? formatMonto(s.valor) : "—"}
                  {s && s.estado !== "ok" && <span className="ml-1 align-middle"><StatusBadge label={s.estado === "cero" ? "Sin caja" : "Bajo colchón"} tone={s.estado === "cero" ? "danger" : "warning"} /></span>}
                </td>
              );
            })}
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
