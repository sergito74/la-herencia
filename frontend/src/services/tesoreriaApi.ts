/**
 * Typed client for the /api/tesoreria contract (see
 * specs/003-tesoreria/contracts/tesoreria-api.md). Each medio keeps its own
 * shape (FR-002) — no unified movimiento type. Read-only except for
 * `validarExcel`, which never persists anything in SQL Server (FR-008) —
 * it only validates and previews an uploaded file, hence it lives outside
 * `apiClient`'s GET-only helper instead of weakening that invariant.
 */

import { API_BASE_URL, apiGet, ApiError, apiPost, apiPostForm } from "@/services/apiClient";

/** 023-conciliacion-tesoreria + 024-traspasos-internos-tesoreria: estado
 * unificado de un movimiento (nunca se guarda, se recalcula siempre —
 * `traspaso_interno` es el 5.º valor que suma 024). */
export type EstadoConciliacion =
  | "sin_documento"
  | "inversion"
  | "pase_caja"
  | "sin_conciliar"
  | "parcialmente_conciliado"
  | "conciliado"
  | "ya_reconocido"
  | "traspaso_interno";

export type Medio =
  | "bna"
  | "galicia"
  | "mercado-libre"
  | "efectivo"
  | "valores-propios"
  | "valores-recibidos"
  | "tarjetas";

export interface MediosResponse {
  medios: Medio[];
}

export interface MovimientoBNA {
  idMovimientoBNA: number;
  fechaHora: string | null;
  concepto: string | null;
  importe: number | null;
  idContacto: number | null;
  contacto: string | null;
  idCarga: number | null;
  fundamento: string | null;
  saldo: number | null;
  estadoConciliacion: EstadoConciliacion | null;
}

export interface MovimientoGalicia {
  idMovimiento: number;
  fecha: string | null;
  descripcion: string | null;
  debitos: number | null;
  creditos: number | null;
  saldo: number | null;
  idContacto: number | null;
  contacto: string | null;
  idCarga: number | null;
  fundamento: string | null;
  estadoConciliacion: EstadoConciliacion | null;
}

export interface MovimientoMercadoLibre {
  idMovimiento: number;
  fecha: string | null;
  descripcion: string | null;
  idOperacion: string | null;
  importe: number | null;
  saldo: number | null;
  idContacto: number | null;
  contacto: string | null;
  estadoConciliacion: EstadoConciliacion | null;
  /** La billetera solo hace de puente entre un banco propio y el pago (034). */
  esConducto?: boolean;
  idOperacionPar?: string | null;
}

export interface PagoEfectivo {
  idPagoEfectivo: number;
  idContacto: number | null;
  fecha: string | null;
  cuenta: string | null;
  caja: string | null;
  numeroDocumento: number | null;
  importeImputado: number | null;
  idOperacion: number | null;
  estadoConciliacion: EstadoConciliacion | null;
}

export interface ValorPropio {
  idValor: number;
  numeroCheque: number | string | null;
  fechaEmision: string | null;
  fechaVencimiento: string | null;
  importe: number | null;
  cobrado: string | null;
  fechaCobro: string | null;
  numeroCuenta: string | null;
  comentarios: string | null;
  estadoConciliacion: EstadoConciliacion | null;
}

export interface ValorRecibido {
  idValor: number;
  numeroValor: number | string | null;
  banco: string | null;
  fechaEmision: string | null;
  fechaVencimiento: string | null;
  fechaCobro: string | null;
  idEmisor: number | null;
  idReceptor: number | null;
  importe: number | null;
  destino: string | null;
  estadoConciliacion: EstadoConciliacion | null;
}

export interface LineaResumenTarjeta {
  idLineaConsumo: number;
  idResumen: number;
  fechaCompra: string | null;
  detalle: string | null;
  importe: number | null;
  idContacto: number | null;
  numeroDocumento: string | null;
}

export type MovimientoPorMedio = {
  bna: MovimientoBNA;
  galicia: MovimientoGalicia;
  "mercado-libre": MovimientoMercadoLibre;
  efectivo: PagoEfectivo;
  "valores-propios": ValorPropio;
  "valores-recibidos": ValorRecibido;
  tarjetas: LineaResumenTarjeta;
};

export interface MovimientosResponse<M extends Medio> {
  items: MovimientoPorMedio[M][];
  page: number;
  pageSize: number;
  total: number;
}

export interface MovimientosParams {
  /** 19/11/2026: "pendientes" = solo lo que falta conciliar. */
  estado?: "pendientes";
  /** Texto (concepto/contacto) o importe exacto. */
  q?: string;
  fechaDesde?: string;
  fechaHasta?: string;
  page?: number;
  pageSize?: number;
  /** 17/12/2026: orden por fecha de todos los movimientos; por defecto, más recientes primero. */
  orden?: "asc" | "desc";
}

export interface CompraCandidata {
  idCompra: number;
  idContacto: number | null;
  numeroDocumento: string | null;
  proveedor: string | null;
  fecha: string | null;
  importe: number | null;
}

export interface ReferenciaOrigen {
  estado: "sin_coincidencia" | "coincidencia_unica" | "ambigua";
  candidatas: CompraCandidata[];
}

export function fetchMedios(): Promise<MediosResponse> {
  return apiGet<MediosResponse>("/api/tesoreria/medios");
}

export function fetchMovimientos<M extends Medio>(
  medio: M,
  params: MovimientosParams
): Promise<MovimientosResponse<M>> {
  return apiGet<MovimientosResponse<M>>(`/api/tesoreria/${medio}/movimientos`, { ...params });
}

export function fetchReferenciaOrigen(
  medio: Medio,
  idMovimiento: number
): Promise<ReferenciaOrigen> {
  return apiGet<ReferenciaOrigen>(
    `/api/tesoreria/${medio}/movimientos/${idMovimiento}/referencia`
  );
}

export interface ExcelValidacionResponse {
  medioDetectado: "bna" | "galicia" | null;
  valido: boolean;
  errores: string[];
  movimientosPrevisualizados: Record<string, unknown>[];
}

async function postArchivo<T>(path: string, archivo: File): Promise<T> {
  const formData = new FormData();
  formData.append("archivo", archivo);

  // 19/11/2026: sin `credentials` no viajaba la sesión y el servidor respondía "Sesión inválida o expirada".
  const response = await fetch(new URL(path, API_BASE_URL), {
    method: "POST",
    body: formData,
    credentials: "include",
  });

  if (!response.ok) {
    const texto = await response.text().catch(() => "");
    let detalle = texto;
    try { const j = JSON.parse(texto); detalle = typeof j.detail === "string" ? j.detail : texto; } catch { /* texto plano */ }
    throw new ApiError(response.status, detalle || response.statusText);
  }

  return (await response.json()) as T;
}

export async function validarExcel(archivo: File): Promise<ExcelValidacionResponse> {
  return postArchivo<ExcelValidacionResponse>("/api/tesoreria/excel/validar", archivo);
}

export type EstadoMovimientoImportado = "nuevo" | "omitidoDuplicado" | "omitidoIncompleto";

export interface ResumenConfirmacion {
  nuevos: number;
  omitidosDuplicado: number;
  omitidosIncompletos: number;
  total: number;
}

export interface ExcelPrevisualizacionConfirmacionResponse {
  medioDetectado: "bna" | "galicia" | null;
  valido: boolean;
  errores: string[];
  movimientosPrevisualizados: (Record<string, unknown> & { estado: EstadoMovimientoImportado })[];
  resumen: ResumenConfirmacion | null;
}

export function previsualizarConfirmacion(
  archivo: File
): Promise<ExcelPrevisualizacionConfirmacionResponse> {
  return postArchivo<ExcelPrevisualizacionConfirmacionResponse>(
    "/api/tesoreria/excel/previsualizar-confirmacion",
    archivo
  );
}

export interface ExcelConfirmacionResponse {
  valido: boolean;
  errores: string[];
  banco: "bna" | "galicia" | null;
  idCarga: number | null;
  insertados: number | null;
  omitidosDuplicado: number | null;
  omitidosIncompletos: number | null;
  total: number | null;
  reprocesado?: boolean | null; // TEC-007/FR-020: el mismo archivo ya se había confirmado
}

export function confirmarCargaExcel(archivo: File): Promise<ExcelConfirmacionResponse> {
  return postArchivo<ExcelConfirmacionResponse>("/api/tesoreria/excel/confirmar", archivo);
}

export interface CargaResumen {
  idCarga: number;
  nombreArchivo: string;
  fechaHoraCarga: string;
  insertados: number;
  omitidosDuplicado: number;
  omitidosIncompletos: number;
  origen: string | null; // TEC-007: "excel" | "pdf"
}

export function fetchCargas(banco: "bna" | "galicia"): Promise<{ items: CargaResumen[] }> {
  return apiGet<{ items: CargaResumen[] }>(`/api/tesoreria/${banco}/cargas`);
}

export function urlExportarValoresPropios(params: MovimientosParams = {}): string {
  const url = new URL("/api/tesoreria/valores-propios/exportar", API_BASE_URL);
  if (params.fechaDesde) url.searchParams.set("fechaDesde", params.fechaDesde);
  if (params.fechaHasta) url.searchParams.set("fechaHasta", params.fechaHasta);
  return url.toString();
}

// ------------------------------------------------------------------ extractos en PDF (04/11/2026)

export interface ExtractoPdfMovimiento {
  fecha: string;
  descripcion: string;
  importe: number;
  saldo: number | null;
  contacto: string | null;
  sinContacto: boolean;
  detalle: string | null;
  fundamento?: string | null; // TEC-007/FR-019: por qué se importó sin confirmar coincidencia
}

export interface ExtractoPdfResultado {
  banco: string;
  nuevos: ExtractoPdfMovimiento[];
  yaCargados: number;
  grabados?: number;
  idCarga?: number;
  reprocesado?: boolean; // TEC-007/FR-020: el mismo archivo ya se había confirmado
}

function formExtracto(archivo: File): FormData {
  const f = new FormData();
  f.append("archivo", archivo);
  return f;
}

export const previsualizarExtractoPdf = (archivo: File) =>
  apiPostForm<ExtractoPdfResultado>("/api/tesoreria/extractos-pdf/previsualizar", formExtracto(archivo));

export const confirmarExtractoPdf = (archivo: File) =>
  apiPostForm<ExtractoPdfResultado>("/api/tesoreria/extractos-pdf/confirmar", formExtracto(archivo));

// 18/11/2026: listados de conciliación para el Estudio (Dropbox/Giamigli de Bolivar SA/Bancos).
export interface ListadoEstudio { banco: string; archivo: string; carpeta?: string; actualizada?: string | null; ok?: boolean; detalle?: string }
export const fetchListadosEstudio = () => apiGet<ListadoEstudio[]>("/api/tesoreria/listados-estudio");
export const actualizarListadosEstudio = () => apiPost<ListadoEstudio[]>("/api/tesoreria/listados-estudio/actualizar", {});

export interface ResumenMedio { saldo: number | null; ultimoMovimiento: string | null; pendientes?: number; importePendiente?: number; pendienteMasViejo?: string | null; ultimaCarga?: string | null }
export const fetchResumenMedio = (medio: Medio) => apiGet<ResumenMedio>(`/api/tesoreria/${medio}/resumen`);

/** 056: Valores propios desde 2021, leídos de la carpeta de cheques electrónicos. */
export interface ChequeEntregado {
  tipo: string; numero: string | null; importe: number; importeUsd: number | null; fechaEntrega: string | null;
  fechaEstimada: boolean; fechaPago: string | null; fechaDebito: string | null; idContacto: number | null;
  proveedor: string | null; detalle: string | null;
  estado: "Debitado" | "A debitar" | "Demorado" | "Sin débito identificado" | "Endosado" | "Anulado";
}
export function fetchChequesEntregados(p: { fechaDesde?: string; fechaHasta?: string; pendientes?: boolean }) {
  const q = new URLSearchParams();
  if (p.fechaDesde) q.set("fechaDesde", p.fechaDesde);
  if (p.fechaHasta) q.set("fechaHasta", p.fechaHasta);
  if (p.pendientes) q.set("pendientes", "true");
  return apiGet<{ items: ChequeEntregado[]; total: number; aDebitar: number; cantidadADebitar: number }>(`/api/tesoreria/cheques-entregados?${q}`);
}
