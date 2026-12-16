import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from "./apiClient";

export type Capa = "R" | "C" | "S";
export interface OrigenLinea { tipo: "documento" | "calculo" | string; tabla?: string; id?: number; descripcion?: string; href?: string | null; factores?: { etiqueta: string; valor: number; unidad: string; clave?: string; ambito?: string; campania?: string }[] }
export interface LineaSim { fecha: string; periodo: string; actividad: string; rubro: string; capa: Capa; moneda: "ARS" | "USD"; importe: number; tc: number; usd: number; origen: OrigenLinea; formula: string; aCompletar: boolean }
export interface PeriodoSim { periodo: string; desde: string; hasta: string; tipo: "semana" | "mes"; campania: string; netoUsd: number; saldoUsd: number; saldoArs: number; tc: number; estado: "ok" | "colchon" | "cero" }
export interface MovimientoReal { fecha: string; contacto: string | null; concepto: string | null; documento: string | null; cuenta: string | null; ars: number; href: string | null }
export interface LineaReal { periodo: string; actividad: string; rubro: string; capa: "R"; ars: number; movimientos?: MovimientoReal[] }
export interface ParametroSim { clave: string; ambito: string; ambitoTexto: string; campania: string; valor: number | null; historico: number | null; unidad: string; origen: "historico" | "usuario" | "a_completar" | string; casos: number; nota: string; tema: string; etiqueta: string; editado?: boolean; heredado?: boolean }
export interface Simulacion {
  id: number; idEscenario: number; ejecutada: string; fechaCorte: string; fechaSaldoInicial: string | null;
  saldoInicialArs: number; saldoInicialUsd: number; saldoMinimoUsd: number; saldoMinimoArs: number; colchonUsd: number;
  fechaPrimerQuiebre: string | null; faltanteUsd: number | null; faltanteArs: number | null;
  banda?: Record<"pesimista" | "optimista", { saldoMinimoUsd: number; fechaPrimerQuiebre: string | null; saldos: Record<string, number> }> | null;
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

export interface EscenarioLista { id: number; nombre: string; descripcion: string | null; esBase: boolean; padre: number | null; nombrePadre: string | null; idSimulacion: number | null; ejecutada: string | null; saldoMinimoUsd: number | null; saldoMinimoArs: number | null; fechaPrimerQuiebre: string | null; faltanteArs: number | null; cambios: number }
export interface Diferencia { clave: string; ambito: string; campania: string; etiqueta: string; ambitoTexto: string; unidad: string; valor: number | null; valorBase: number | null; heredado: boolean; efectoUsd: number; valorTexto?: string | null; valorBaseTexto?: string | null }
export interface Comparacion { idSimulacion: number; idEscenario: number; escenario: string; esBase: boolean; ejecutada: string; saldoMinimoUsd: number; saldoMinimoArs: number; fechaPrimerQuiebre: string | null; faltanteArs: number | null; resultadoPorCampania: Record<string, number> }
export const listarEscenarios = () => apiGet<EscenarioLista[]>(`${base}/escenarios`);
export const crearEscenario = (body: { nombre: string; idPadre: number; descripcion?: string | null }) => apiPost<{ id: number }>(`${base}/escenarios`, body);
export const modificarEscenario = (id: number, body: { nombre: string; descripcion?: string | null }) => apiPatch<{ ok: boolean }>(`${base}/escenarios/${id}`, body);
export const bajaEscenario = (id: number) => apiDelete(`${base}/escenarios/${id}`);
export const diferenciasEscenario = (id: number) => apiGet<Diferencia[]>(`${base}/escenarios/${id}/diferencias`);
export const compararSimulaciones = (ids: number[]) => apiGet<Comparacion[]>(`${base}/comparar`, { simulaciones: ids.join(",") });

export type TipoLinea = "canje" | "tarjeta_agro" | "echeq_descuento" | "prestamo";
export interface LineaCredito { id: number; tipo: TipoLinea; entidad: string; moneda: "ARS" | "USD"; tope: number; usado: number; tasaAnual: number; plazoDias: number; vigenciaHasta: string | null; recargoPct: number; comisionPct: number; amortizacion: Amortizacion }
export type Amortizacion = "vencimiento" | "frances" | "aleman";
export type LineaCreditoNueva = Omit<LineaCredito, "id">;
export interface OpcionFinanciamiento { idLinea: number; tipo: TipoLinea; tipoTexto: string; entidad: string; moneda: "ARS" | "USD"; tasaAnual: number; plazoDias: number; costoAnualUsd: number; disponible: number; disponibleUsd: number; montoUsd: number; monto: number; fecha: string; vencimiento: string; devolucion: number; costoUsd: number; venceAntes: boolean; revisar: boolean; amortizacion: Amortizacion; cuotas: number }
export interface PalancaAplicada { id: number; escenario: number; propia: boolean; idLinea: number; tipo: TipoLinea; tipoTexto: string; entidad: string; moneda: "ARS" | "USD"; tasaAnual: number; plazoDias: number; montoUsd: number; montoMoneda: number; fecha: string; vencimiento: string }
export interface Financiamiento { necesidadUsd: number; fecha: string | null; recupera: string | null; opciones: OpcionFinanciamiento[]; aplicadas: PalancaAplicada[] }
export const listarLineas = () => apiGet<{ tipos: Record<TipoLinea, string>; lineas: LineaCredito[] }>(`${base}/lineas`);
export const crearLinea = (body: LineaCreditoNueva) => apiPost<{ id: number }>(`${base}/lineas`, body);
export const modificarLinea = (id: number, body: LineaCreditoNueva) => apiPut<{ id: number }>(`${base}/lineas/${id}`, body);
export const bajaLinea = (id: number) => apiDelete(`${base}/lineas/${id}`);
export const financiamientoSimulacion = (idSim: number) => apiGet<Financiamiento>(`${base}/simulaciones/${idSim}/financiamiento`);
export const aplicarPalanca = (idEsc: number, body: { idLinea: number; fecha: string; montoUsd: number }) => apiPost<{ id: number }>(`${base}/escenarios/${idEsc}/palancas`, body);
export const quitarPalanca = (idEsc: number, idEvento: number) => apiDelete(`${base}/escenarios/${idEsc}/palancas/${idEvento}`);

export type TipoEvento = "granizo" | "sequia" | "inundacion";
export interface EventoRiesgo { id: number; escenario: number; propio: boolean; tipo: TipoEvento; campania: string; fecha: string | null; ambito: string; porcentaje: number; detalle: { pasto?: number; gastado?: number } }
export type EventoRiesgoNuevo = Pick<EventoRiesgo, "tipo" | "campania" | "fecha" | "ambito" | "porcentaje" | "detalle">;
export interface PolizaSim { id: number; escenario: number; propio: boolean; campania: string; cultivo: string; lotes: string; sumaHaUsd: number | null; tasaPct: number; franquiciaPct: number; formaPago: "contado" | "cosecha" | "canje"; fechaPago: string | null; dias: number; tipoFranquicia: "deducible" | "no_deducible"; inicioCobertura: string | null; recargoPct: number; canjeTHa: number | null }
export type PolizaNueva = Omit<PolizaSim, "id" | "escenario" | "propio">;
export interface RiesgoEscenario { campanias: string[]; cultivos: { id: string; nombre: string }[]; lotes: { id: string; nombre: string; cultivos: Record<string, string> }[]; eventos: EventoRiesgo[]; polizas: PolizaSim[] }
export const riesgoEscenario = (idEsc: number) => apiGet<RiesgoEscenario>(`${base}/escenarios/${idEsc}/riesgo`);
export const guardarEvento = (idEsc: number, body: EventoRiesgoNuevo, id?: number) =>
  id ? apiPut<{ id: number }>(`${base}/escenarios/${idEsc}/eventos/${id}`, body) : apiPost<{ id: number }>(`${base}/escenarios/${idEsc}/eventos`, body);
export const quitarEvento = (idEsc: number, id: number) => apiDelete(`${base}/escenarios/${idEsc}/eventos/${id}`);
export const guardarPoliza = (idEsc: number, body: PolizaNueva, id?: number) =>
  id ? apiPut<{ id: number }>(`${base}/escenarios/${idEsc}/polizas/${id}`, body) : apiPost<{ id: number }>(`${base}/escenarios/${idEsc}/polizas`, body);
export const quitarPoliza = (idEsc: number, id: number) => apiDelete(`${base}/escenarios/${idEsc}/polizas/${id}`);

export interface Sensibilidad { pct: number; saldoMinimoUsd: number; quiebre: string | null; filas: { etiqueta: string; menos: number; mas: number; variacion: string; quiebreMenos: string | null; quiebreMas: string | null }[] }
export interface AlternativaOportunidad { nombre: string; detalle: string; resultadoUsd: Record<string, number>; totalUsd: number; saldoMinimoUsd: number; primerQuiebre: string | null }
export interface MargenCultivo { cultivo: string; nombre: string; ha: number; rinde: number; precio: number; ingresoHa: number; costoHa: number; margenHa: number; fechaVenta: string }
export interface Oportunidad {
  id: "mezcla" | "silo" | "recria" | "pastaje" | "seguro"; titulo: string; pregunta: string; campania?: string; nota: string;
  alternativas: AlternativaOportunidad[]; supuestos: { clave: string; texto: string; aCompletar: boolean }[]; tabla?: MargenCultivo[];
}
export const oportunidadesSimulacion = (idSim: number) => apiGet<{ simulacion: number; oportunidades: Oportunidad[] }>(`${base}/simulaciones/${idSim}/oportunidades`);
export const sensibilidadSimulacion = (idSim: number, pct = 10) => apiGet<Sensibilidad>(`${base}/simulaciones/${idSim}/sensibilidad`, { pct: String(pct) });

export type FormaPagoInversion = "contado" | "cuotas" | "anticipo";
export interface InversionNueva { descripcion: string; actividad: "agricultura" | "ganaderia" | "estructura"; fecha: string; moneda: "ARS" | "USD"; importe: number; forma: FormaPagoInversion; cuotas: number | null; anticipoPct: number | null }
export interface InversionSim extends InversionNueva { id: number; propio: boolean; pagos: { fecha: string; importe: number; texto: string }[] }
export interface InversionesEscenario { actividades: Record<string, string>; formas: Record<FormaPagoInversion, string>; inversiones: InversionSim[]; excluidas: { fecha: string; rubro: string; centro: string; contacto: string | null; ars: number; usd: number }[] }
export const inversionesEscenario = (idEsc: number) => apiGet<InversionesEscenario>(`${base}/escenarios/${idEsc}/inversiones`);
export const guardarInversion = (idEsc: number, body: InversionNueva, id?: number) =>
  id ? apiPut<{ id: number }>(`${base}/escenarios/${idEsc}/inversiones/${id}`, body) : apiPost<{ id: number }>(`${base}/escenarios/${idEsc}/inversiones`, body);
export const quitarInversion = (idEsc: number, id: number) => apiDelete(`${base}/escenarios/${idEsc}/inversiones/${id}`);

export interface SimulacionLista { id: number; ejecutada: string; fechaCorte: string; saldoMinimoUsd: number }
export interface FilaPlanReal { bloque: string; titulo: string; plan: number; real: number; diferencia: number; rubrosPlan: { rubro: string; ars: number }[]; rubrosReal: { rubro: string; ars: number }[] }
export interface PlanVsReal { desde: string; realHasta: string | null; simulacion: { id: number; ejecutada: string }; meses: { mes: string; parcial: boolean; filas: FilaPlanReal[]; neto: { plan: number; real: number; diferencia: number } }[] }
export const simulacionesEscenario = (idEsc: number) => apiGet<SimulacionLista[]>(`${base}/escenarios/${idEsc}/simulaciones`);
export const planVsReal = (idSim: number) => apiGet<PlanVsReal>(`${base}/simulaciones/${idSim}/plan-vs-real`);

export interface Backtest { idSimulacion: number; ejecutada?: string; desde: string; desdeFecha: string; hasta: string; meses: PlanVsReal["meses"]; saldos: { mes: string; real: number; proyectado: number }[] }
export const ultimoBacktest = () => apiGet<Backtest | null>(`${base}/backtest`);
export const correrBacktest = () => apiPost<Backtest>(`${base}/backtest`, {});

export interface CeldaPlan { cultivos: { id: number; nombre: string }[]; origen: "plan" | "rotacion" | "usuario"; uso: "agricola" | "ganadero" | "sin uso" }
export interface ResumenCampania {
  campania: string; lluvioso: boolean; haAgricola: number; haGanadera: number; porCultivo: Record<string, number>;
  objetivos: Record<string, number | null>; receptividad: number | null; capacidadEv: number; haForraje: number;
  margenAgricolaUsd?: number; margenAgricolaHa?: number | null; margenGanaderoUsd?: number; margenGanaderoHa?: number | null;
  resultadoUsd?: number; inversionVientresUsd?: number; saldoMinimoUsd?: number | null; fechaSaldoMinimo?: string | null;
  vientresCierre?: number | null; cabezasCierre?: number | null; evInvierno?: number | null; cargaEvHa?: number | null; valorHaciendaUsd?: number | null;
  variacionProduccionUsd?: number; variacionPrecioUsd?: number; implantacionUsd?: number; resultadoEconomicoUsd?: number;
  capitalUsd?: number; rentabilidadPct?: number | null; tasaReferenciaPct?: number; flujoCajaUsd?: number; necesidadFinanciamientoUsd?: number | null;
}
export interface PlanCampanias {
  campanias: string[];
  lotes: { lote: number; numero: string; ha: number; haEncharcada: number; anegable: boolean; celdas: Record<string, CeldaPlan> }[];
  opciones: { id: number; nombre: string; forraje: boolean }[];
  resumen: ResumenCampania[];
  avisos: { campania: string; lote: string; texto: string }[];
  simulacion: { id: number; ejecutada: string } | null;
  esBase: boolean;
}
export const planCampanias = (idEsc: number) => apiGet<PlanCampanias>(`${base}/escenarios/${idEsc}/plan`);
export const cambiarLotePlan = (idEsc: number, lote: number, campania: string, cultivos: number[] | null) =>
  apiPut<{ ok: boolean }>(`${base}/escenarios/${idEsc}/plan/lotes`, { lote, campania, cultivos });
export const marcarLluvioso = (idEsc: number, campania: string, lluvioso: boolean) =>
  apiPut<{ ok: boolean }>(`${base}/escenarios/${idEsc}/plan/lluviosos`, { campania, lluvioso });
export const marcarAnegable = (idEsc: number, lote: number, anegable: boolean) =>
  apiPut<{ ok: boolean }>(`${base}/escenarios/${idEsc}/plan/anegables`, { lote, anegable });
