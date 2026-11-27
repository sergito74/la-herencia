import { apiGet, apiPost, apiPutForm } from "@/services/apiClient";

export type VistaGanaderia = "ejercicio" | "campania";
export type MonedaGanaderia = "USD" | "ARS";

export interface FilaResultado {
  grupo: string;
  rubro: string;
  abreDetalle: boolean;
  valores: Record<string, number | null>;
}

export interface IndicadoresPeriodo {
  ventasNetas: number;
  ingresoNeto: number;
  margenBruto: number;
  estructura: number;
  resultadoOperativo: number;
  costoDirecto: number;
  haGanaderas: number;
  mbHa: number | null;
  costoDirectoHa: number | null;
  kgVendidos: number;
  cabezasVendidas: number;
  kgProducidos: number | null;
  kgHa?: number | null;
  costoPorKg: number | null;
  ev: number | null;
  evHa: number | null;
  sinInventario: boolean;
}

export interface ResultadoGanadero {
  vista: VistaGanaderia;
  moneda: MonedaGanaderia;
  conversion: string | null;
  periodos: { clave: string; desde: string; hasta: string; sinInventario: boolean }[];
  grupos: { grupo: string; titulo: string; signo: number }[];
  filas: FilaResultado[];
  indicadores: Record<string, IndicadoresPeriodo>;
  avisos: { periodo: string; texto: string }[];
  nota?: string | null;
}

export interface DetalleItem {
  fecha: string | null;
  documento: string | null;
  contacto: string | null;
  importe: number;
  enlace: string | null;
}

export const fetchResultadoGanadero = (vista: VistaGanaderia, moneda: MonedaGanaderia, desde: string, hasta: string,
  establecimiento?: number) =>
  apiGet<ResultadoGanadero>("/api/ganaderia/resultado", { vista, moneda, desde, hasta, establecimiento });

export const fetchDetalleGanadero = (grupo: string, rubro: string, periodo: string, vista: VistaGanaderia,
  establecimiento?: number) =>
  apiGet<{ items: DetalleItem[] }>("/api/ganaderia/resultado/detalle", { grupo, rubro, periodo, vista, establecimiento });

export const recalcularResultadoGanadero = () => apiPost<{ ok: boolean }>("/api/ganaderia/resultado/recalcular", {});

// ---------------------------------------------------------------- stock (US2)

export type DuenoFiltro = "todos" | "propia" | "terceros";

export interface FilaStock {
  idCategoria: number;
  categoria: string;
  cabezas: number;
  kg: number;
  kgEstimado: boolean;
  ev: number;
  dueno: "Propia" | "De terceros";
  duenoNombre: string | null;
  idEstablecimiento: number;
  establecimiento: string;
}

export interface StockHacienda {
  fecha: string;
  bases: { establecimiento: string; fecha: string; origen: string }[];
  categorias: FilaStock[];
  sinExplicar: { categoria: string; diferencia: number; establecimiento: string; dueno: string | null }[];
  totalCabezas: number;
  totalEv: number;
}

export interface MovimientoHacienda {
  id: number;
  fecha: string;
  tipo: string;
  categoriaNombre: string;
  categoriaDestinoNombre: string | null;
  cabezas: number;
  kg: number | null;
  kgEstimado: boolean;
  duenoNombre: string | null;
  establecimientoNombre: string;
  fuente: string;
  motivo: string | null;
  anulado: boolean;
  idVenta: number | null;
  enlace: string | null;
}

export interface MovimientoNuevo {
  fecha: string;
  tipo: string;
  categoria: number;
  categoriaDestino?: number | null;
  cabezas: number;
  kg?: number | null;
  dueno?: number | null;
  establecimiento: number;
  establecimientoDestino?: number | null;
  causa?: string | null;
  motivo?: string | null;
  confirmar?: boolean;
}

export const fetchStock = (fecha: string, establecimiento?: number, dueno: DuenoFiltro = "todos") =>
  apiGet<StockHacienda>("/api/ganaderia/stock", { fecha, establecimiento, dueno });

export const fetchMovimientos = (desde?: string, hasta?: string, tipo?: string, establecimiento?: number) =>
  apiGet<{ items: MovimientoHacienda[] }>("/api/ganaderia/movimientos", { desde, hasta, tipo, establecimiento });

export const fetchCategoriasHacienda = () => apiGet<{ items: { id: number; nombre: string }[] }>("/api/ganaderia/categorias");

export const registrarMovimiento = (m: MovimientoNuevo) => apiPost<{ id: number }>("/api/ganaderia/movimientos", m);

export const anularMovimiento = (id: number, motivo: string) =>
  apiPost<{ ok: boolean }>(`/api/ganaderia/movimientos/${id}/anular`, { motivo });

export const registrarRecuento = (r: {
  fecha: string; establecimiento: number; origen?: string; observaciones?: string | null;
  detalle: { categoria: number; dueno?: number | null; cabezas: number }[];
}) => apiPost<{ id: number; diferencias: { categoria: string; dueno: number | null; diferencia: number }[] }>(
  "/api/ganaderia/recuentos", r);

export interface ReservaForrajera {
  id: number; tipo: string; campania: string; fecha: string; fuente: string; observaciones: string | null;
  costoPesos: number; costoDolares: number; pctConsumido: number; estado: string;
  saldoPesos: number; saldoDolares: number;
  consumos: { id: number; fecha: string; pct: number; motivo: string | null }[];
}

export const fetchReservas = (fecha: string) =>
  apiGet<{ fecha: string; items: ReservaForrajera[]; saldoPesos: number; saldoDolares: number }>("/api/ganaderia/reservas?fecha=" + fecha);

export const registrarConsumoReserva = (id: number, c: { fecha: string; porcentaje: number; motivo?: string }) =>
  apiPost<{ ok: boolean }>("/api/ganaderia/reservas/" + id + "/consumos", c);


// ---------- 052 E2 · Valuación al cierre (US3) ----------

export interface CategoriaCierre {
  idCategoria: number;
  categoria: string;
  cabezas: number;
  kgCab: number;
  kgEstimado: boolean;
  precioKg: number | null;
  fuente: string | null;
  fechaDato?: string | null;
  corregido?: boolean;
  valorBruto: number | null;
  valorNeto: number | null;
  valorUSD: number | null;
}

export interface ValuacionVigente {
  valor: number;
  estado: "Confirmada" | "AReconfirmar";
  origen: "Calculada" | "InformadoEstudio";
  fecha: string;
}

export interface CierreGanadero {
  ejercicio: string;
  fechaCierre: string;
  categorias: CategoriaCierre[];
  faltanPrecios: string[];
  pctGastosVenta: number;
  tcBna: number | null;
  valorBruto: number;
  valorNeto: number;
  valorUSD: number;
  produccionUSD: number | null;
  tenenciaUSD: number | null;
  huellaStock: string;
  avisos: string[];
  vigente: ValuacionVigente | null;
}

export interface LecturaPrecios {
  leidos: string[];
  conservadosManuales: number;
  noLeidos: { categoria: string; mensaje: string }[];
}

/** `anio` = año de inicio del ejercicio (2025 = 2025/26). */
export function fetchCierre(anio: number): Promise<CierreGanadero> {
  return apiGet<CierreGanadero>(`/api/ganaderia/cierre/${anio}`);
}

export function leerPreciosCierre(anio: number): Promise<LecturaPrecios> {
  return apiPost<LecturaPrecios>(`/api/ganaderia/cierre/${anio}/precios/leer`, {});
}

/** Corrige o da de alta a mano un precio de cierre. Sin lectura previa, `respaldo` (el adjunto) es obligatorio. */
export function corregirPrecioCierre(anio: number, idCategoria: number, precioKg: number, fechaDato: string,
  motivo: string, respaldo?: File | null): Promise<{ ok: boolean }> {
  const form = new FormData();
  form.append("precioKg", String(precioKg));
  form.append("fechaDato", fechaDato);
  if (motivo.trim()) form.append("motivo", motivo.trim());
  if (respaldo) form.append("respaldo", respaldo);
  return apiPutForm<{ ok: boolean }>(`/api/ganaderia/cierre/${anio}/precios/${idCategoria}`, form);
}

export function confirmarCierre(anio: number, huellaStock: string): Promise<{ idValuacion: number; estado: string }> {
  return apiPost<{ idValuacion: number; estado: string }>(`/api/ganaderia/cierre/${anio}/confirmar`, { huellaStock });
}
