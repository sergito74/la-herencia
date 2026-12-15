import { apiGet, apiPost, apiPut } from "./apiClient";

export type Capa = "R" | "C" | "S";
export interface OrigenLinea { tipo: "documento" | "calculo" | string; tabla?: string; id?: number; descripcion?: string; href?: string | null; factores?: { etiqueta: string; valor: number; unidad: string; clave?: string; ambito?: string; campania?: string }[] }
export interface LineaSim { fecha: string; periodo: string; actividad: string; rubro: string; capa: Capa; moneda: "ARS" | "USD"; importe: number; tc: number; usd: number; origen: OrigenLinea; formula: string; aCompletar: boolean }
export interface PeriodoSim { periodo: string; desde: string; hasta: string; tipo: "semana" | "mes"; campania: string; netoUsd: number; saldoUsd: number; saldoArs: number; tc: number; estado: "ok" | "colchon" | "cero" }
export interface MovimientoReal { fecha: string; contacto: string | null; concepto: string | null; documento: string | null; cuenta: string | null; ars: number; href: string | null }
export interface LineaReal { periodo: string; actividad: string; rubro: string; capa: "R"; ars: number; movimientos?: MovimientoReal[] }
export interface ParametroSim { clave: string; ambito: string; ambitoTexto: string; campania: string; valor: number | null; historico: number | null; unidad: string; origen: "historico" | "usuario" | "a_completar" | string; casos: number; nota: string; tema: string; etiqueta: string; editado?: boolean }
export interface Simulacion {
  id: number; idEscenario: number; ejecutada: string; fechaCorte: string; fechaSaldoInicial: string | null;
  saldoInicialArs: number; saldoInicialUsd: number; saldoMinimoUsd: number; saldoMinimoArs: number; colchonUsd: number;
  fechaPrimerQuiebre: string | null; faltanteUsd: number | null; faltanteArs: number | null;
  rodeo?: { mes: string; campania: string; total: number; vientres: number; categorias: Record<string, number> }[];
  parametros: ParametroSim[]; lineas: LineaSim[]; periodos: PeriodoSim[]; real: { lineas: LineaReal[]; saldos: { periodo: string; saldoArs: number }[] };
}
export interface Escenario { id: number; nombre: string; ultima: { id: number; ejecutada: string; fechaCorte: string } | null }
export interface Supuesto { tipo: "parametro" | "compromiso"; clave?: string; ambito?: string; tema?: string; etiqueta: string; ambitoTexto: string; valor: number | null; unidad: string; nota?: string; href?: string | null; fecha?: string }
export interface CambioParametro { clave: string; ambito: string; campania: string; valor: number | null; restaurar?: boolean; copiarASiguientes?: boolean }

const base = "/api/simulador";
export const escenarioBase = () => apiGet<Escenario>(`${base}/base`);
export const obtenerSimulacion = (id: number) => apiGet<Simulacion>(`${base}/simulaciones/${id}`);
export const recalcular = (idEscenario: number) => apiPost<{ idSimulacion: number }>(`${base}/escenarios/${idEscenario}/recalcular`, {});
export const parametrosEscenario = (idEscenario: number, tema?: string) =>
  apiGet<{ temas: Record<string, string>; filas: ParametroSim[] }>(`${base}/escenarios/${idEscenario}/parametros`, { tema });
export const guardarParametros = (idEscenario: number, cambios: CambioParametro[]) =>
  apiPut<{ guardados: number }>(`${base}/escenarios/${idEscenario}/parametros`, cambios);
export const supuestosSimulacion = (id: number) => apiGet<Supuesto[]>(`${base}/simulaciones/${id}/supuestos`);
