"use client";

import { useState } from "react";

import { formatFecha, formatMoneda, formatMontoCorto, type MonedaFormato } from "@/lib/format";
import type { PeriodoSim, Simulacion } from "@/services/simuladorApi";

import { tcReal, tituloCorto, tituloPeriodo, type Moneda } from "./datos";

const ALTO = 280;
const ANCHO = 960;
const M = { izq: 72, der: 16, arr: 16, aba: 32 };

interface Punto { x: number; y: number; valor: number; titulo: string; real: boolean; periodo?: PeriodoSim; fecha: string }

/** Saldo de caja: real hasta hoy (continua), proyectado después (punteada), colchón y cero. SVG propio. */
export function GraficoSaldo({ sim, moneda, onPeriodo }: { sim: Simulacion; moneda: Moneda; onPeriodo: (p: PeriodoSim) => void }) {
  const [foco, setFoco] = useState<Punto | null>(null);
  const fmt: MonedaFormato = moneda === "USD" ? "Dolares" : "Pesos";
  const tc = tcReal(sim);
  const reales = [...sim.real.saldos].sort((a, b) => a.periodo.localeCompare(b.periodo));
  const valores: { valor: number; titulo: string; real: boolean; periodo?: PeriodoSim; fecha: string }[] = [
    ...reales.map((s) => ({ valor: moneda === "USD" ? s.saldoArs / tc : s.saldoArs, titulo: tituloCorto(`${s.periodo}-01`), real: true, fecha: `${s.periodo}-01` })),
    { valor: moneda === "USD" ? sim.saldoInicialUsd : sim.saldoInicialArs, titulo: "Hoy", real: true, fecha: sim.fechaCorte },
    ...sim.periodos.map((p) => ({ valor: moneda === "USD" ? p.saldoUsd : p.saldoArs, titulo: tituloPeriodo(p), real: false, periodo: p, fecha: p.hasta })),
  ];
  const colchon = moneda === "USD" ? sim.colchonUsd : sim.colchonUsd * tc;
  const enMoneda = (p: PeriodoSim, usd: number | undefined) => (usd === undefined ? undefined : moneda === "USD" ? usd : usd * p.tc);
  const banda = sim.banda ? sim.periodos.map((p) => ({ pes: enMoneda(p, sim.banda!.pesimista.saldos[p.periodo]), opt: enMoneda(p, sim.banda!.optimista.saldos[p.periodo]) })) : [];
  const extremosBanda = banda.flatMap((b) => [b.pes, b.opt]).filter((v): v is number => v !== undefined);
  const min = Math.min(0, colchon, ...valores.map((v) => v.valor), ...extremosBanda);
  const max = Math.max(colchon, ...valores.map((v) => v.valor), ...extremosBanda);
  const paso = pasoRedondo((max - min) / 5);
  const yMin = Math.floor(min / paso) * paso;
  const yMax = Math.ceil(max / paso) * paso;
  const marcas: number[] = [];
  for (let v = yMin; v <= yMax + paso / 2; v += paso) marcas.push(v);
  const n = valores.length;
  const x = (i: number) => M.izq + (i * (ANCHO - M.izq - M.der)) / Math.max(1, n - 1);
  const y = (v: number) => M.arr + ((yMax - v) * (ALTO - M.arr - M.aba)) / (yMax - yMin || 1);
  const puntos: Punto[] = valores.map((v, i) => ({ ...v, x: x(i), y: y(v.valor) }));
  const iHoy = reales.length;
  const linea = (ps: Punto[]) => ps.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const cadaCuanto = Math.ceil(n / 12);
  const quiebre = sim.fechaPrimerQuiebre ? puntos.find((p) => p.periodo && p.periodo.desde <= sim.fechaPrimerQuiebre! && sim.fechaPrimerQuiebre! <= p.periodo.hasta) : undefined;
  const minimo = moneda === "USD" ? sim.saldoMinimoUsd : sim.saldoMinimoArs;
  const desc = `Saldo mínimo ${formatMoneda(minimo, fmt)}; ${sim.fechaPrimerQuiebre ? `primer quiebre bajo el colchón el ${formatFecha(sim.fechaPrimerQuiebre)}` : "sin quiebre en 5 campañas"}.`;

  return (
    <figure className="relative">
      <svg viewBox={`0 0 ${ANCHO} ${ALTO}`} className="h-[280px] w-full" role="img" aria-labelledby="graf-saldo-t graf-saldo-d" preserveAspectRatio="none">
        <title id="graf-saldo-t">Saldo de caja proyectado</title>
        <desc id="graf-saldo-d">{desc}</desc>
        {/* franjas bajo colchón y bajo cero */}
        {y(colchon) > M.arr && <rect x={x(iHoy)} y={Math.max(M.arr, y(colchon))} width={ANCHO - M.der - x(iHoy)} height={Math.max(0, Math.min(y(0), ALTO - M.aba) - Math.max(M.arr, y(colchon)))} className="fill-status-warning-bg" />}
        {y(0) < ALTO - M.aba && <rect x={x(iHoy)} y={y(0)} width={ANCHO - M.der - x(iHoy)} height={ALTO - M.aba - y(0)} className="fill-status-danger-bg" />}
        {marcas.map((v) => (
          <g key={v}>
            <line x1={M.izq} x2={ANCHO - M.der} y1={y(v)} y2={y(v)} className="stroke-border" strokeWidth={0.5} />
            <text x={M.izq - 6} y={y(v) + 4} textAnchor="end" className="fill-ink-secondary text-[11px]">{formatMontoCorto(v, fmt)}</text>
          </g>
        ))}
        <line x1={M.izq} x2={ANCHO - M.der} y1={y(0)} y2={y(0)} className="stroke-status-danger" strokeWidth={1} strokeDasharray="1 3" />
        <text x={ANCHO - M.der} y={y(0) - 4} textAnchor="end" className="fill-status-danger text-[11px]">Sin caja</text>
        <line x1={M.izq} x2={ANCHO - M.der} y1={y(colchon)} y2={y(colchon)} className="stroke-status-warning" strokeWidth={1} strokeDasharray="6 4" />
        <text x={ANCHO - M.der} y={y(colchon) - 4} textAnchor="end" className="fill-status-warning text-[11px]">Colchón {formatMontoCorto(colchon, fmt)}</text>
        <line x1={x(iHoy)} x2={x(iHoy)} y1={M.arr} y2={ALTO - M.aba} className="stroke-ink-secondary" strokeDasharray="3 3" />
        <text x={x(iHoy) + 4} y={M.arr + 10} className="fill-ink-secondary text-[11px]">Hoy</text>
        {banda.length > 0 && (() => {
          const arriba = banda.map((b, i) => `${i ? "L" : "M"}${x(iHoy + 1 + i).toFixed(1)},${y(b.opt ?? 0).toFixed(1)}`).join(" ");
          const abajo = [...banda].reverse().map((b, i) => `L${x(iHoy + banda.length - i).toFixed(1)},${y(b.pes ?? 0).toFixed(1)}`).join(" ");
          return <path d={`${arriba} ${abajo} Z`} className="fill-finance-light stroke-finance" strokeWidth={1} strokeDasharray="2 2" opacity={0.7} />;
        })()}
        <path d={linea(puntos.slice(0, iHoy + 1))} fill="none" className="stroke-ink-primary" strokeWidth={2} />
        <path d={linea(puntos.slice(iHoy))} fill="none" className="stroke-finance" strokeWidth={2} strokeDasharray="4 3" />
        {puntos.map((p, i) => i % cadaCuanto === 0 && (
          <text key={`x${i}`} x={p.x} y={ALTO - 12} textAnchor="middle" className="fill-ink-secondary text-[11px]">{p.periodo ? tituloCorto(p.periodo.desde) : p.titulo}</text>
        ))}
        {quiebre && (
          <g>
            <circle cx={quiebre.x} cy={quiebre.y} r={5} className="fill-status-warning stroke-surface" strokeWidth={2} />
            <text x={quiebre.x + 8} y={quiebre.y + 14} className="fill-status-warning text-[11px]">Quiebre {formatFecha(sim.fechaPrimerQuiebre)}</text>
          </g>
        )}
        {puntos.map((p, i) => (
          <rect key={`h${i}`} x={p.x - (ANCHO - M.izq) / n / 2} y={M.arr} width={(ANCHO - M.izq) / n} height={ALTO - M.arr - M.aba}
            fill="transparent" tabIndex={p.periodo ? 0 : -1} role={p.periodo ? "button" : undefined}
            aria-label={`${p.titulo}: ${formatMoneda(p.valor, fmt)}`}
            className={p.periodo ? "cursor-pointer outline-none focus:fill-finance-light/40" : ""}
            onMouseEnter={() => setFoco(p)} onMouseLeave={() => setFoco(null)} onFocus={() => setFoco(p)} onBlur={() => setFoco(null)}
            onClick={() => p.periodo && onPeriodo(p.periodo)}
            onKeyDown={(e) => { if (e.key === "Enter" && p.periodo) onPeriodo(p.periodo); }} />
        ))}
        {foco && <circle cx={foco.x} cy={foco.y} r={4} className="fill-surface stroke-finance" strokeWidth={2} pointerEvents="none" />}
      </svg>
      {foco && (
        <div className="pointer-events-none absolute top-2 rounded border border-border bg-surface px-2 py-1 text-xs shadow"
          style={{ left: `${Math.min(80, (foco.x / ANCHO) * 100)}%` }}>
          <div className="font-medium">{foco.titulo}</div>
          <div className="tabular-nums">{formatMoneda(foco.valor, fmt)}</div>
          <div className="text-ink-secondary">{foco.real ? "Real" : "Saldo proyectado"}</div>
          {(() => {
            const i = foco.periodo ? sim.periodos.indexOf(foco.periodo) : -1;
            const b = i >= 0 ? banda[i] : undefined;
            return b && b.pes !== undefined && b.opt !== undefined
              ? <div className="tabular-nums text-ink-secondary">Entre {formatMoneda(b.pes, fmt)} y {formatMoneda(b.opt, fmt)}</div> : null;
          })()}
        </div>
      )}
      <figcaption className="mt-1 flex flex-wrap gap-4 text-xs text-ink-secondary">
        <span className="flex items-center gap-1"><svg width="20" height="6" aria-hidden><line x1="0" x2="20" y1="3" y2="3" className="stroke-ink-primary" strokeWidth={2} /></svg>Real</span>
        <span className="flex items-center gap-1"><svg width="20" height="6" aria-hidden><line x1="0" x2="20" y1="3" y2="3" className="stroke-finance" strokeWidth={2} strokeDasharray="4 3" /></svg>Saldo proyectado</span>
        {banda.length > 0 && <span className="flex items-center gap-1"><svg width="20" height="10" aria-hidden><rect x="0.5" y="0.5" width="19" height="9" className="fill-finance-light stroke-finance" strokeDasharray="2 2" /></svg>Todo mal a la vez y todo bien a la vez: precios, rinde y hacienda de la peor y la mejor campaña desde 2020</span>}
        <span className="flex items-center gap-1"><svg width="20" height="6" aria-hidden><line x1="0" x2="20" y1="3" y2="3" className="stroke-status-warning" strokeDasharray="6 4" /></svg>Colchón {formatMontoCorto(colchon, fmt)}</span>
        <span className="flex items-center gap-1"><svg width="20" height="6" aria-hidden><line x1="0" x2="20" y1="3" y2="3" className="stroke-status-danger" strokeDasharray="1 3" /></svg>Sin caja</span>
      </figcaption>
    </figure>
  );
}

function pasoRedondo(bruto: number): number {
  if (!(bruto > 0)) return 1;
  const p = 10 ** Math.floor(Math.log10(bruto));
  const f = bruto / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
}
