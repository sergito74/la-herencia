"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { NumberInput } from "@/components/ui/NumberInput";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatFecha, formatMoneda, type MonedaFormato } from "@/lib/format";
import type { CambioParametro, LineaSim, ParametroSim, Simulacion } from "@/services/simuladorApi";

import { importeLinea, importeReal, tcReal, tituloMes, type Moneda } from "./datos";
import type { CeldaElegida } from "./PlanillaFlujo";
import { textoOrigen, textoValor } from "./PlanillaParametros";

/** Contenido del panel lateral de una celda: total y líneas Real / Comprometido / Supuesto. */
export function DetalleCelda({ sim, eleccion, moneda, puedeEditar, onGuardar, guardando }: {
  sim: Simulacion; eleccion: CeldaElegida; moneda: Moneda; puedeEditar: boolean;
  onGuardar: (c: CambioParametro) => void; guardando: boolean;
}) {
  const fmt: MonedaFormato = moneda === "USD" ? "Dolares" : "Pesos";
  const { celda } = eleccion;
  const tc = tcReal(sim);
  const comp = celda.lineas.filter((l) => l.capa === "C");
  const sup = celda.lineas.filter((l) => l.capa === "S");

  return (
    <div className="space-y-4 px-4 py-3 text-sm">
      <div className="flex items-baseline justify-between">
        <span className="text-ink-secondary">Total</span>
        <span className="text-lg font-semibold tabular-nums">{formatMoneda(celda.valor, fmt)}</span>
      </div>

      {celda.reales.length > 0 && (
        <section>
          <h3 className="mb-1 flex items-center gap-2 font-medium"><StatusBadge label="Real" tone="neutral" /></h3>
          <ul className="divide-y divide-border">
            {celda.reales.flatMap((l) => l.movimientos ?? []).map((m, i) => (
              <li key={i} className="py-2">
                <div className="flex justify-between gap-2">
                  <span>{m.contacto ?? m.concepto}</span>
                  <span className="whitespace-nowrap tabular-nums">{formatMoneda(moneda === "USD" ? m.ars / tc : m.ars, fmt)}</span>
                </div>
                <div className="text-xs text-ink-secondary">
                  Pagado {formatFecha(m.fecha)}{m.cuenta ? ` · ${m.cuenta}` : ""}{m.documento ? ` · ${m.documento}` : ""}{m.concepto && m.contacto ? ` · ${m.concepto}` : ""}
                </div>
                {m.href
                  ? <Link href={m.href} className="text-xs font-medium text-finance hover:underline">Ver documento</Link>
                  : <span className="text-xs text-ink-muted">Movimiento del extracto, sin documento asociado</span>}
              </li>
            ))}
          </ul>
          {celda.reales.some((l) => !l.movimientos) && (
            <ul className="divide-y divide-border">
              {celda.reales.filter((l) => !l.movimientos).map((l, i) => (
                <li key={i} className="flex justify-between py-1"><span>{tituloMes(l.periodo)}</span><span className="tabular-nums">{formatMoneda(importeReal(l, moneda, tc), fmt)}</span></li>
              ))}
            </ul>
          )}
        </section>
      )}

      {comp.length > 0 && (
        <section>
          <h3 className="mb-1"><span className="rounded border border-finance"><StatusBadge label="Comprometido" tone="neutral" /></span></h3>
          <ul className="divide-y divide-border">{comp.map((l, i) => <LineaDocumento key={i} l={l} moneda={moneda} />)}</ul>
        </section>
      )}

      {sup.length > 0 && (
        <section>
          <h3 className="mb-1"><StatusBadge label="Supuesto" tone="neutral" /></h3>
          <ul className="divide-y divide-border">
            {sup.map((l, i) => l.origen.tipo === "documento"
              ? <LineaDocumento key={i} l={l} moneda={moneda} />
              : <LineaSupuesta key={i} l={l} moneda={moneda} sim={sim} puedeEditar={puedeEditar} onGuardar={onGuardar} guardando={guardando} />)}
          </ul>
        </section>
      )}
    </div>
  );
}

function LineaDocumento({ l, moneda }: { l: LineaSim; moneda: Moneda }) {
  const fmt: MonedaFormato = moneda === "USD" ? "Dolares" : "Pesos";
  return (
    <li className="py-2">
      <div className="flex justify-between gap-2">
        <span>{l.origen.descripcion}</span>
        <span className="whitespace-nowrap tabular-nums">{formatMoneda(importeLinea(l, moneda), fmt)}</span>
      </div>
      <div className="flex items-center justify-between gap-2 text-xs text-ink-secondary">
        <span>Pago {formatFecha(l.fecha)} · {l.formula}{l.moneda === "USD" && moneda === "ARS" ? ` · ${formatMoneda(l.importe, "Dolares")}` : ""}</span>
        {l.aCompletar && <StatusBadge label="A completar" tone="warning" icono />}
      </div>
      {l.origen.href && <Link href={l.origen.href} className="text-xs font-medium text-finance hover:underline">Ver documento</Link>}
    </li>
  );
}

function LineaSupuesta({ l, moneda, sim, puedeEditar, onGuardar, guardando }: {
  l: LineaSim; moneda: Moneda; sim: Simulacion; puedeEditar: boolean; onGuardar: (c: CambioParametro) => void; guardando: boolean;
}) {
  const fmt: MonedaFormato = moneda === "USD" ? "Dolares" : "Pesos";
  const o = l.origen as unknown as { clave?: string; ambito?: string; campania?: string };
  const p: ParametroSim | undefined = sim.parametros.find((x) => x.clave === o.clave && (x.ambito || "") === (o.ambito || "") && (x.campania || "") === (o.campania || ""))
    ?? sim.parametros.find((x) => x.clave === o.clave && (x.ambito || "") === (o.ambito || ""));
  const [valor, setValor] = useState<number | null>(p?.valor ?? null);
  return (
    <li className="py-2">
      <div className="flex justify-between gap-2">
        <span className="italic text-ink-secondary">{formatFecha(l.fecha)}</span>
        <span className="whitespace-nowrap italic tabular-nums text-ink-secondary">{formatMoneda(importeLinea(l, moneda), fmt)}</span>
      </div>
      <div className="mt-1 text-xs"><span className="font-medium">Cómo se calcula: </span>{l.formula}</div>
      {l.aCompletar && <div className="mt-1"><StatusBadge label="A completar" tone="warning" icono /></div>}
      {p && (
        <div className="mt-2 rounded bg-surface-sunken p-2 text-xs">
          <div className="font-medium">{p.etiqueta}{p.ambitoTexto ? ` · ${p.ambitoTexto}` : ""}{p.campania ? ` · ${p.campania}` : ""}</div>
          <div className="text-ink-secondary">{textoValor(p)} {p.unidad} · {textoOrigen(p)}</div>
          {puedeEditar && (
            <div className="mt-2 flex items-center gap-2">
              <NumberInput value={valor} onChange={setValor} maxDecimales={4} className="w-32" title={p.etiqueta} />
              <span>{p.unidad}</span>
              <Button size="sm" variant="secondary" disabled={guardando || valor === null || valor === p.valor}
                onClick={() => onGuardar({ clave: p.clave, ambito: p.ambito, campania: p.campania, valor })}>Guardar</Button>
            </div>
          )}
        </div>
      )}
    </li>
  );
}
