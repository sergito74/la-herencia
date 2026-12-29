"use client";

import { Fragment, useMemo, useState } from "react";

import { Button } from "@/components/ui/Button";
import { CeldaNumerica } from "@/components/ui/CeldaNumerica";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatMonto, formatNumero, numeroAEdicionLocal, parseNumeroLocal } from "@/lib/format";
import type { CambioParametro, ParametroSim } from "@/services/simuladorApi";

const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];

/** Valor de un parámetro con el formato del sistema, según su unidad. */
export function textoValor(p: Pick<ParametroSim, "valor" | "unidad">): string {
  if (p.valor === null || p.valor === undefined) return "—";
  if (p.unidad === "mes") return MESES[Math.round(p.valor) - 1] ?? "—";
  if (p.unidad === "%") return `${formatNumero(p.valor, { max: 3 })} %`;
  if (p.unidad === "$" || p.unidad.startsWith("US$")) return formatMonto(p.valor);
  return formatNumero(p.valor, { max: 3 });
}

export function textoOrigen(p: ParametroSim): string {
  if (p.editado || p.nota === "Definido por Sergio") return "Cargado a mano";
  if (p.origen === "a_completar") return p.nota ? `A completar: ${p.nota}` : "A completar";
  return p.nota || (p.casos > 1 ? `Promedio (${p.casos} campañas)` : "Último dato");
}

function unidadVisible(u: string): string {
  return u.replace("US$", "us$");
}

type Clave = string;
const k = (clave: string, ambito: string, campania: string): Clave => `${clave}|${ambito}|${campania}`;

/** Planilla de parámetros de un tema: filas por parámetro (agrupadas por cultivo o rubro), campañas en columnas. */
export function PlanillaParametros({ filas, puedeEditar, guardando, onGuardar }: {
  filas: ParametroSim[]; puedeEditar: boolean; guardando: boolean; onGuardar: (cambios: CambioParametro[]) => void;
}) {
  const [borrador, setBorrador] = useState<Record<Clave, string>>({});
  const campanias = useMemo(() => [...new Set(filas.map((f) => f.campania))].sort(), [filas]);
  const porCelda = useMemo(() => new Map(filas.map((f) => [k(f.clave, f.ambito, f.campania), f])), [filas]);
  const grupos = useMemo(() => {
    const g = new Map<string, { clave: string; ambito: string; etiqueta: string; unidad: string }[]>();
    for (const f of filas) {
      const nombre = f.ambitoTexto || "General";
      const lista = g.get(nombre) ?? [];
      if (!lista.some((x) => x.clave === f.clave && x.ambito === f.ambito)) lista.push({ clave: f.clave, ambito: f.ambito, etiqueta: f.etiqueta, unidad: f.unidad });
      g.set(nombre, lista);
    }
    return [...g.entries()].sort(([a], [b]) => (a === "General" ? -1 : b === "General" ? 1 : a.localeCompare(b)));
  }, [filas]);
  const pendientes = Object.entries(borrador).filter(([key, v]) => {
    const f = porCelda.get(key);
    return f && v.trim() !== "" && parseNumeroLocal(v) !== f.valor;
  });

  const guardar = () => {
    onGuardar(pendientes.map(([key, v]) => {
      const f = porCelda.get(key)!;
      return { clave: f.clave, ambito: f.ambito, campania: f.campania, valor: parseNumeroLocal(v) };
    }));
    setBorrador({});
  };

  return (
    <div className="space-y-2">
      {puedeEditar && (
        <div className="flex items-center gap-2">
          <Button variant="primary" size="sm" disabled={!pendientes.length || guardando} onClick={guardar}>Guardar</Button>
          {pendientes.length > 0 && <span className="text-xs text-ink-secondary">{pendientes.length === 1 ? "1 valor modificado" : `${pendientes.length} valores modificados`}</span>}
        </div>
      )}
      <div className="max-h-[65vh] overflow-auto rounded border border-border">
        <table className="min-w-full border-separate border-spacing-0 text-sm">
          <thead className="sticky top-0 z-20 bg-surface-sunken">
            <tr>
              <th scope="col" className="sticky left-0 z-30 min-w-64 border-b border-border bg-surface-sunken px-3 py-1.5 text-left font-medium">Dato</th>
              {campanias.map((c) => <th key={c} scope="col" className="whitespace-nowrap border-b border-border px-3 py-1.5 text-right font-medium">{c || "Todas las campañas"}</th>)}
              {puedeEditar && <th scope="col" className="border-b border-border px-3 py-1.5" />}
            </tr>
          </thead>
          <tbody>
            {grupos.map(([grupo, params]) => (
              <Fragment key={grupo}>
                <tr><th colSpan={campanias.length + 2} scope="rowgroup" className="sticky left-0 bg-surface px-3 pb-1 pt-3 text-left text-xs font-semibold uppercase tracking-wide text-ink-secondary">{grupo}</th></tr>
                {params.map((pr) => {
                  const celdasFila = campanias.map((c) => porCelda.get(k(pr.clave, pr.ambito, c)));
                  const editadas = celdasFila.filter((f) => f?.editado);
                  const primera = celdasFila.find(Boolean);
                  return (
                    <tr key={`${pr.clave}|${pr.ambito}`}>
                      <th scope="row" className="sticky left-0 z-10 bg-surface px-3 py-1 text-left font-normal">
                        {pr.etiqueta} <span className="text-ink-secondary">({unidadVisible(pr.unidad)})</span>
                      </th>
                      {campanias.map((c, i) => {
                        const f = celdasFila[i];
                        if (!f) return <td key={c} className="px-3 py-1 text-right text-ink-muted">—</td>;
                        const key = k(f.clave, f.ambito, f.campania);
                        const enBorrador = key in borrador;
                        const tono = enBorrador || f.editado ? "bg-finance-light" : f.origen === "a_completar" ? "bg-status-warning-bg" : "";
                        return (
                          <td key={c} title={textoOrigen(f)} className={`whitespace-nowrap px-2 py-1 text-right tabular-nums ${tono}`}>
                            {puedeEditar && f.unidad !== "mes" ? (
                              <CeldaNumerica value={enBorrador ? borrador[key] : f.valor === null ? "" : numeroAEdicionLocal(f.valor)} maxDecimales={4}
                                onChange={(v) => setBorrador((b) => ({ ...b, [key]: v }))}
                                className={`w-28 rounded border border-transparent bg-transparent px-1 text-right hover:border-border focus:border-finance focus:outline-none ${f.editado || enBorrador ? "" : "text-ink-secondary"}`} />
                            ) : <span className={f.editado ? "" : "text-ink-secondary"}>{textoValor(f)}</span>}
                            {f.origen === "a_completar" && !f.editado && <span className="ml-1"><StatusBadge label="A completar" tone="warning" icono /></span>}
                          </td>
                        );
                      })}
                      {puedeEditar && (
                        <td className="whitespace-nowrap px-2 py-1 text-right">
                          {primera && campanias.length > 1 && primera.campania && (
                            <Button size="sm" variant="ghost" disabled={guardando} title="Usa el valor de la primera campaña en todas las siguientes"
                              onClick={() => {
                                const key = k(primera.clave, primera.ambito, primera.campania);
                                const v = key in borrador ? parseNumeroLocal(borrador[key]) : primera.valor;
                                onGuardar([{ clave: primera.clave, ambito: primera.ambito, campania: primera.campania, valor: v, copiarASiguientes: true }]);
                              }}>Copiar a las siguientes</Button>
                          )}
                          {editadas.length > 0 && (
                            <Button size="sm" variant="ghost" disabled={guardando}
                              onClick={() => onGuardar(editadas.map((f) => ({ clave: f!.clave, ambito: f!.ambito, campania: f!.campania, valor: null, restaurar: true })))}>Volver al histórico</Button>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
