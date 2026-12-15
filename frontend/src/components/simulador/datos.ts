/** Armado de la planilla del simulador a partir de una simulación (sin llamadas a la API). */
import type { LineaReal, LineaSim, PeriodoSim, Simulacion } from "@/services/simuladorApi";

export type Moneda = "ARS" | "USD";
export type VerPor = "campania" | "mes" | "semana";
export type Estado = "ok" | "colchon" | "cero";

export interface Columna {
  clave: string;
  titulo: string;
  real: boolean;
  /** Períodos del simulador que entran en la columna (vacío si es real). */
  periodos: PeriodoSim[];
  /** Meses reales (aaaa-mm) que entran en la columna. */
  mesesReales: string[];
  campania: string;
  /** Campaña futura cerrada: un clic en el encabezado la abre en meses. */
  plegada?: boolean;
}

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

export function tituloMes(aaaamm: string): string {
  const [a, m] = aaaamm.split("-");
  return `${MESES[Number(m) - 1]} ${a}`;
}

export function tituloCorto(fechaIso: string): string {
  const [a, m] = fechaIso.split("-");
  return `${MESES[Number(m) - 1]}-${a.slice(2)}`;
}

function ddmm(fechaIso: string): string {
  const [, m, d] = fechaIso.split("-");
  return `${d}/${m}`;
}

export function tituloPeriodo(p: PeriodoSim): string {
  return p.tipo === "semana" ? `${ddmm(p.desde)} al ${ddmm(p.hasta)}` : tituloMes(p.desde.slice(0, 7));
}

function campaniaDeMes(aaaamm: string): string {
  const [a, m] = aaaamm.split("-").map(Number);
  return m >= 7 ? `${a}/${a + 1}` : `${a - 1}/${a}`;
}

/** TC para pasar a dólares lo real (el del saldo de hoy). */
export function tcReal(sim: Simulacion): number {
  return sim.saldoInicialUsd ? sim.saldoInicialArs / sim.saldoInicialUsd : 1;
}

export function columnas(sim: Simulacion, verPor: VerPor, abiertas: Set<string>): Columna[] {
  const meses = [...new Set(sim.real.saldos.map((s) => s.periodo))].sort();
  const actual = sim.periodos[0]?.campania ?? "";
  const cols: Columna[] = [];
  if (verPor === "campania") {
    if (meses.length) cols.push({ clave: "real", titulo: `${actual} real`, real: true, periodos: [], mesesReales: meses, campania: actual });
    const porCamp = new Map<string, PeriodoSim[]>();
    for (const p of sim.periodos) porCamp.set(p.campania, [...(porCamp.get(p.campania) ?? []), p]);
    for (const [c, ps] of porCamp) cols.push({ clave: `c:${c}`, titulo: c === actual ? `${c} a venir` : c, real: false, periodos: ps, mesesReales: [], campania: c });
    return cols;
  }
  for (const m of meses) cols.push({ clave: `r:${m}`, titulo: tituloMes(m), real: true, periodos: [], mesesReales: [m], campania: campaniaDeMes(m) });
  const semanas = sim.periodos.filter((p) => p.tipo === "semana");
  if (verPor === "semana") {
    for (const p of semanas) cols.push({ clave: `p:${p.periodo}`, titulo: tituloPeriodo(p), real: false, periodos: [p], mesesReales: [], campania: p.campania });
    return cols;
  }
  // Mes: la campaña actual con sus primeras semanas y luego meses; las futuras cerradas salvo que se abran.
  for (const p of sim.periodos) {
    if (p.campania !== actual && !abiertas.has(p.campania)) {
      const ult = cols[cols.length - 1];
      if (ult && ult.plegada && ult.campania === p.campania) ult.periodos.push(p);
      else cols.push({ clave: `c:${p.campania}`, titulo: p.campania, real: false, periodos: [p], mesesReales: [], campania: p.campania, plegada: true });
      continue;
    }
    cols.push({ clave: `p:${p.periodo}`, titulo: tituloPeriodo(p), real: false, periodos: [p], mesesReales: [], campania: p.campania });
  }
  return cols;
}

export const ACTIVIDADES: Record<string, string> = {
  ingresos: "Ingresos",
  agricultura: "Agricultura",
  ganaderia: "Hacienda",
  estructura: "Gastos de estructura",
  impuestos: "Impuestos",
  financiero: "Financiero",
};
const ORDEN = Object.keys(ACTIVIDADES);

export interface Fila { actividad: string; rubro: string }

export function filas(sim: Simulacion): Fila[] {
  const vistas = new Map<string, Fila>();
  for (const l of [...sim.real.lineas, ...sim.lineas]) vistas.set(`${l.actividad}|${l.rubro}`, { actividad: l.actividad, rubro: l.rubro });
  return [...vistas.values()].sort((a, b) => {
    const oa = ORDEN.indexOf(a.actividad), ob = ORDEN.indexOf(b.actividad);
    return (oa < 0 ? 99 : oa) - (ob < 0 ? 99 : ob) || a.rubro.localeCompare(b.rubro);
  });
}

export function importeLinea(l: LineaSim, moneda: Moneda): number {
  if (moneda === "USD") return l.usd;
  return l.moneda === "ARS" ? l.importe : l.usd * l.tc;
}

export function importeReal(l: LineaReal, moneda: Moneda, tc: number): number {
  return moneda === "USD" ? l.ars / tc : l.ars;
}

export interface Celda { valor: number; lineas: LineaSim[]; reales: LineaReal[]; aCompletar: boolean }

/** Índice (columna, actividad|rubro) → importe y líneas. */
export function celdas(sim: Simulacion, cols: Columna[], moneda: Moneda): Map<string, Celda> {
  const tc = tcReal(sim);
  const colDePeriodo = new Map<string, string>();
  const colDeMes = new Map<string, string>();
  for (const c of cols) {
    c.periodos.forEach((p) => colDePeriodo.set(p.periodo, c.clave));
    c.mesesReales.forEach((m) => colDeMes.set(m, c.clave));
  }
  const out = new Map<string, Celda>();
  const tomar = (k: string) => {
    let c = out.get(k);
    if (!c) out.set(k, (c = { valor: 0, lineas: [], reales: [], aCompletar: false }));
    return c;
  };
  for (const l of sim.lineas) {
    const col = colDePeriodo.get(l.periodo);
    if (!col) continue;
    const c = tomar(`${col}|${l.actividad}|${l.rubro}`);
    c.valor += importeLinea(l, moneda);
    c.lineas.push(l);
    c.aCompletar ||= l.aCompletar;
  }
  for (const l of sim.real.lineas) {
    const col = colDeMes.get(l.periodo);
    if (!col) continue;
    const c = tomar(`${col}|${l.actividad}|${l.rubro}`);
    c.valor += importeReal(l, moneda, tc);
    c.reales.push(l);
  }
  return out;
}

export interface SaldoColumna { valor: number; estado: Estado }

export function saldoColumna(sim: Simulacion, col: Columna, moneda: Moneda): SaldoColumna | null {
  if (col.real) {
    const ult = [...sim.real.saldos].filter((s) => col.mesesReales.includes(s.periodo)).sort((a, b) => a.periodo.localeCompare(b.periodo)).pop();
    if (!ult) return null;
    return { valor: moneda === "USD" ? ult.saldoArs / tcReal(sim) : ult.saldoArs, estado: "ok" };
  }
  const p = col.periodos[col.periodos.length - 1];
  if (!p) return null;
  const peor: Estado = col.periodos.some((x) => x.estado === "cero") ? "cero" : col.periodos.some((x) => x.estado === "colchon") ? "colchon" : "ok";
  return { valor: moneda === "USD" ? p.saldoUsd : p.saldoArs, estado: peor };
}

export function estadoDe(p: PeriodoSim): Estado {
  return p.estado;
}
