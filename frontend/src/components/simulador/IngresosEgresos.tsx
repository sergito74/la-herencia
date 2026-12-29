"use client";

import { Fragment, useMemo, useState } from "react";

import { formatMonto } from "@/lib/format";
import type { Simulacion } from "@/services/simuladorApi";

import { importeLinea, importeReal, tcReal, type Moneda } from "./datos";

type Bloque = "agricultura" | "ganaderia" | "otros" | "estructura" | "impuestos" | "financiero" | "credito" | "iva" | "socios";
const ACTIVIDADES: { id: Bloque; titulo: string; margen: boolean }[] = [
  { id: "agricultura", titulo: "Agricultura", margen: true },
  { id: "ganaderia", titulo: "Hacienda", margen: true },
  { id: "otros", titulo: "Otros ingresos", margen: false },
  { id: "estructura", titulo: "Gastos de estructura y administración", margen: false },
  { id: "impuestos", titulo: "Impuestos", margen: false },
  { id: "financiero", titulo: "Financiero", margen: false },
  { id: "iva", titulo: "IVA (cobrado en las ventas y pagado al fisco, fuera del resultado)", margen: false },
  { id: "credito", titulo: "Créditos tomados y devueltos (capital, fuera del resultado)", margen: false },
  { id: "socios", titulo: "Socios (aportes y retiros, fuera del resultado)", margen: false },
];

/** A qué actividad va un importe: los ingresos reales vienen sin actividad y se ubican por su rubro. */
function bloqueDe(actividad: string, rubro: string): Bloque {
  if (/^IVA (cobrado|a pagar)/.test(rubro)) return "iva";
  if (/^(crédito tomado|devolución de crédito)$/i.test(rubro)) return "credito";
  if (actividad === "socios" || /cuenta de socios/i.test(rubro)) return "socios";
  if (/resultados financieros/i.test(rubro)) return "financiero";
  if (actividad === "agricultura" || actividad === "ganaderia" || actividad === "impuestos" || actividad === "financiero") return actividad;
  if (actividad === "ingresos") {
    if (/hacienda|pastaje|ternero|vaca|novillo|vaquillona/i.test(rubro)) return "ganaderia";
    if (/soja|ma[ií]z|trigo|girasol|cebada|sorgo|grano|cosecha/i.test(rubro)) return "agricultura";
    return "otros";
  }
  return "estructura";
}

interface Celdas { [campania: string]: number }
interface Rubro { rubro: string; ingreso: boolean; valores: Celdas }

/** Ingresos, egresos y margen por actividad y campaña (lo real de la campaña actual más lo proyectado). */
export function IngresosEgresos({ sim, moneda }: { sim: Simulacion; moneda: Moneda }) {
  const [abiertos, setAbiertos] = useState<Set<string>>(new Set());
  const { campanias, porBloque } = useMemo(() => {
    const tc = tcReal(sim);
    const camps = [...new Set(sim.periodos.map((p) => p.campania))];
    const actual = camps[0];
    const mapa = new Map<string, Rubro>();
    const sumar = (bloque: Bloque, rubro: string, camp: string, v: number) => {
      const ingreso = v > 0;
      const k = `${bloque}|${ingreso ? "i" : "e"}|${rubro}`;
      const r = mapa.get(k) ?? { rubro, ingreso, valores: {} };
      r.valores[camp] = (r.valores[camp] ?? 0) + v;
      mapa.set(k, r);
    };
    for (const l of sim.real.lineas) sumar(bloqueDe(l.actividad, l.rubro), l.rubro, actual, importeReal(l, moneda, tc));
    for (const l of sim.lineas) {
      const camp = sim.periodos.find((p) => p.periodo === l.periodo)?.campania ?? actual;
      sumar(bloqueDe(l.actividad, l.rubro), l.rubro, camp, importeLinea(l, moneda));
    }
    const porBloque = new Map<Bloque, { ingresos: Rubro[]; egresos: Rubro[] }>();
    for (const [k, r] of mapa) {
      const b = k.split("|")[0] as Bloque;
      const g = porBloque.get(b) ?? { ingresos: [], egresos: [] };
      (r.ingreso ? g.ingresos : g.egresos).push(r);
      porBloque.set(b, g);
    }
    porBloque.forEach((g) => { g.ingresos.sort((a, b) => a.rubro.localeCompare(b.rubro)); g.egresos.sort((a, b) => a.rubro.localeCompare(b.rubro)); });
    return { campanias: camps, porBloque };
  }, [sim, moneda]);

  const total = (rs: Rubro[], c: string) => rs.reduce((s, r) => s + (r.valores[c] ?? 0), 0);
  const unidad = moneda === "USD" ? "us$" : "$";
  const num = (v: number) => (Math.abs(v) < 0.005 ? <span className="text-ink-muted">—</span> : formatMonto(v));
  const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
  const alternar = (k: string) => setAbiertos((a) => { const n = new Set(a); if (n.has(k)) n.delete(k); else n.add(k); return n; });

  const filaGrupo = (clave: string, titulo: string, rs: Rubro[]) => {
    if (!rs.length) return null;
    const abierto = abiertos.has(clave);
    return (
      <Fragment key={clave}>
        <tr>
          <th scope="row" className="sticky left-0 bg-surface py-1 pl-6 pr-3 text-left font-normal">
            <button type="button" aria-expanded={abierto} onClick={() => alternar(clave)} className="hover:underline">
              {abierto ? "▾" : "▸"} {titulo}
            </button>
          </th>
          {campanias.map((c) => <td key={c} className={td}>{num(total(rs, c))}</td>)}
        </tr>
        {abierto && rs.map((r) => (
          <tr key={r.rubro} className="text-ink-secondary">
            <th scope="row" className="sticky left-0 bg-surface py-1 pl-12 pr-3 text-left font-normal">{r.rubro}</th>
            {campanias.map((c) => <td key={c} className={td}>{num(r.valores[c] ?? 0)}</td>)}
          </tr>
        ))}
      </Fragment>
    );
  };

  const todos = [...porBloque.entries()].filter(([b]) => b !== "socios" && b !== "credito" && b !== "iva").flatMap(([, g]) => [...g.ingresos, ...g.egresos]);

  return (
    <div className="space-y-2">
      <p className="text-xs text-ink-secondary">
        La campaña {campanias[0]} suma lo cobrado y pagado desde el 1/7 más lo que falta hasta el 30/6. La administración general queda fuera del margen de cada actividad, y los aportes y retiros de socios fuera del resultado.
      </p>
      <div className="max-h-[70vh] overflow-auto rounded border border-border">
        <table className="min-w-full border-separate border-spacing-0 text-sm">
          <caption className="sr-only">Ingresos, egresos y margen por actividad y campaña, en {unidad}</caption>
          <thead className="sticky top-0 z-20 bg-surface-sunken">
            <tr>
              <th scope="col" className="sticky left-0 z-30 min-w-72 border-b border-border bg-surface-sunken px-3 py-1.5 text-left font-medium">Actividad ({unidad})</th>
              {campanias.map((c) => <th key={c} scope="col" className="whitespace-nowrap border-b border-border px-3 py-1.5 text-right font-medium">{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {ACTIVIDADES.filter((a) => porBloque.has(a.id)).map((a) => {
              const g = porBloque.get(a.id)!;
              return (
                <Fragment key={a.id}>
                  <tr>
                    <th scope="rowgroup" colSpan={campanias.length + 1} className="sticky left-0 bg-surface px-3 pb-1 pt-3 text-left text-xs font-semibold uppercase tracking-wide text-ink-secondary">{a.titulo}</th>
                  </tr>
                  {filaGrupo(`${a.id}|i`, "Ingresos", g.ingresos)}
                  {filaGrupo(`${a.id}|e`, "Egresos", g.egresos)}
                  {a.margen && (
                    <tr className="font-medium">
                      <th scope="row" className="sticky left-0 bg-surface py-1 pl-6 pr-3 text-left">Margen {a.titulo.toLowerCase()}</th>
                      {campanias.map((c) => <td key={c} className={`${td} border-t border-border`}>{num(total([...g.ingresos, ...g.egresos], c))}</td>)}
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
          <tfoot className="sticky bottom-0 z-20">
            <tr>
              <th scope="row" className="sticky left-0 z-30 border-t-2 border-border-strong bg-surface-sunken px-3 py-1.5 text-left font-semibold">Resultado de la campaña</th>
              {campanias.map((c) => {
                const v = total(todos, c);
                return <td key={c} className={`whitespace-nowrap border-t-2 border-border-strong bg-surface-sunken px-3 py-1.5 text-right font-semibold tabular-nums`}>{formatMonto(v)}</td>;
              })}
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}
