import { apiDelete, apiGet, apiPost, apiPostForm, apiPut, apiPutForm } from "@/services/apiClient";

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
  idDueno?: number | null;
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

export interface Establecimiento {
  id: number;
  nombre: string;
}

export const fetchEstablecimientos = () => apiGet<{ items: Establecimiento[] }>("/api/ganaderia/establecimientos");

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

// -------------------------------------------------------------------- Sanidad (052 E2, US4: T073/T074)

export interface ProductoSanitario {
  idProducto: number;
  producto?: string | null;
  nombre?: string | null;
  tipo: string;
  dosisPorCabeza: number;
  unidadDosis: string;
  carenciaDias: number | null;
  fuenteCarencia: string | null;
  sinCarencia?: boolean;
  marcaReferencia?: string | null;
  estadoDefinicion?: string | null;
  notaClinica?: string | null;
  fuenteVerificable?: string | null;
  ajustadoManual?: boolean;
  rubros?: { idRubro: number; rubro: string; esPrincipal: boolean }[];
}

export interface ProductoSanitarioInput {
  tipo: string;
  dosisPorCabeza: number;
  unidadDosis: string;
  carenciaDias: number | null;
  fuenteCarencia: string | null;
}

export interface ProductoCatalogo {
  idProducto: number;
  producto: string;
  tipo?: string | null;
  unidadBase?: string | null;
}

export interface PlanRenglon {
  idPlan?: number;
  ejercicio?: number;
  idCategoria: number;
  categoria?: string | null;
  mes: number;
  idProducto: number;
  producto?: string | null;
  dosisPorCabeza: number;
  obligatoria: boolean;
}

export interface CampaniaOficial {
  idCampaniaOficial?: number;
  ejercicio?: number;
  periodo: string;
  desde: string;
  hasta: string;
}

export interface PlanSanitario {
  ejercicio: string;
  renglones: PlanRenglon[];
  campanias: CampaniaOficial[];
  periodos: string[];
}

export interface PreviewPlan {
  ejercicio: number;
  conteos: { nuevos: number; existentes: number; incompletos: number; total: number };
  filas: (FilaImportacion & { producto?: string | null; mes?: number | null; dosisPorCabeza?: number | null })[];
  reprocesado: boolean;
  idImportacion?: number;
}

export interface Frasco {
  idFrasco: number;
  idProducto: number;
  producto?: string | null;
  serie: string;
  nroSenasa: string | null;
  vencimiento: string;
  dosisIniciales: number;
  dosisDisponibles: number;
  anulado?: boolean;
}

export interface TrabajoVeterinario {
  idTrabajo: number;
  fecha: string;
  tipo: string;
  idCategoria: number | null;
  categoria: string | null;
  cabezas: number;
  resultadoPositivo: number | null;
  resultadoNegativo: number | null;
  detalle: string | null;
  idCompra: number | null;
  numeroFactura: string | null;
  anulado: boolean;
}

export interface FacturaVeterinario {
  idCompra: number;
  fecha: string;
  tipoDocumento: string | null;
  numeroDocumento: string | null;
  importe: number | null;
  moneda: string | null;
}

export interface Observado {
  idObservado: number;
  caravana: string;
  cuig: string | null;
  motivo: string;
  fecha: string;
  resultado: string | null;
  destino: string | null;
  idTrabajo: number | null;
  anulado: boolean;
}

export interface ActaVacunacion {
  idActa: number;
  fecha: string;
  idEstablecimiento: number;
  respaldo: string | null;
  tipoArchivo: string | null;
  renglones: number;
  cabezas: number;
  anulado: boolean;
}

export interface DiferenciaActa {
  idActa: number;
  fecha: string;
  diferencias: { idCategoria: number; categoria: string | null; cabezasActa: number; cabezasTeorica: number; diferencia: number }[];
}

export interface FilaImportacion {
  fila: number;
  estado: "nueva" | "existente" | "incompleta";
  fundamento: string;
  categoria?: string | null;
  cabezas?: number | null;
}

export interface PreviewActa {
  fecha: string;
  establecimiento: number;
  tipoArchivo: string;
  conteos: { nuevos: number; existentes: number; incompletos: number; total: number };
  filas: FilaImportacion[];
  reprocesado: boolean;
  idActa?: number;
}

export interface RequerimientoSanitario {
  ejercicio: string;
  campania: string | null;
  desde?: string;
  hasta?: string;
  fecha?: string;
  aviso?: string | null;
  renglones: {
    idProducto: number; producto: string | null; unidadDosis: string | null;
    dosisNecesarias: number; dosisDisponibles: number; faltante: number;
  }[];
}

export interface AvisoSanitario {
  tipo: string;
  texto: string;
}

export const fetchProductosSanitarios = () =>
  apiGet<{ items: ProductoSanitario[]; tipos: string[] }>("/api/ganaderia/sanidad/productos");

export const guardarProductoSanitario = (idProducto: number, body: ProductoSanitarioInput) =>
  apiPut<{ ok: boolean }>(`/api/ganaderia/sanidad/productos/${idProducto}`, body);

export const buscarProductosCatalogo = (q: string) =>
  apiGet<ProductoCatalogo[]>("/api/stock/productos", { q, limite: 30 });

export const fetchPlanSanitario = (ejercicio: number) =>
  apiGet<PlanSanitario>(`/api/ganaderia/sanidad/plan/${ejercicio}`);

export const guardarPlanSanitario = (
  ejercicio: number,
  body: {
    renglones: { idCategoria: number; mes: number; idProducto: number; dosisPorCabeza: number; obligatoria: boolean }[];
    campanias: { periodo: string; desde: string; hasta: string }[];
  },
) => apiPut<{ ok: boolean; renglones: number; campanias: number }>(`/api/ganaderia/sanidad/plan/${ejercicio}`, body);

export function importarPlanSanitario(ejercicio: number, archivo: File, confirmar: boolean): Promise<PreviewPlan> {
  const form = new FormData();
  form.append("archivo", archivo);
  form.append("confirmar", String(confirmar));
  return apiPostForm<PreviewPlan>(`/api/ganaderia/sanidad/plan/${ejercicio}/importar`, form);
}

export const fetchFrascos = () => apiGet<{ items: Frasco[] }>("/api/ganaderia/sanidad/frascos");

export const fetchTrabajos = () =>
  apiGet<{ items: TrabajoVeterinario[]; tipos: string[] }>("/api/ganaderia/sanidad/trabajos");

export const fetchFacturasVeterinario = () =>
  apiGet<{ items: FacturaVeterinario[] }>("/api/ganaderia/sanidad/facturas-veterinario");

export const crearTrabajo = (body: Record<string, unknown>) =>
  apiPost<{ idTrabajo: number }>("/api/ganaderia/sanidad/trabajos", body);

export const fetchObservados = () => apiGet<{ items: Observado[] }>("/api/ganaderia/sanidad/observados");

export const crearObservado = (body: Record<string, unknown>) =>
  apiPost<{ idObservado: number }>("/api/ganaderia/sanidad/observados", body);

export const fetchActas = () =>
  apiGet<{ items: ActaVacunacion[]; contraste: DiferenciaActa[] }>("/api/ganaderia/sanidad/actas");

export const urlArchivoActa = (idActa: number) => `/api/ganaderia/sanidad/actas/${idActa}/archivo`;

/** Acta en Excel: `preview=true` sólo previsualiza (no escribe). */
export function importarActaExcel(archivo: File, fecha: string, establecimiento: number, preview: boolean): Promise<PreviewActa> {
  const form = new FormData();
  form.append("archivo", archivo);
  form.append("fecha", fecha);
  form.append("establecimiento", String(establecimiento));
  return apiPostForm<PreviewActa>(`/api/ganaderia/sanidad/actas/${preview ? "previsualizar" : "confirmar"}`, form);
}

/** Acta escaneada (PDF/JPEG) con renglones tipeados a mano (TEC-024). Conserva el archivo original. */
export function importarActaManual(archivo: File, fecha: string, establecimiento: number,
  renglones: { categoria: string; cabezas: number }[], preview: boolean): Promise<PreviewActa> {
  const form = new FormData();
  form.append("archivo", archivo);
  form.append("fecha", fecha);
  form.append("establecimiento", String(establecimiento));
  form.append("renglones", JSON.stringify(renglones));
  return apiPostForm<PreviewActa>(`/api/ganaderia/sanidad/actas/manual/${preview ? "previsualizar" : "confirmar"}`, form);
}

export const fetchRequerimiento = (ejercicio?: number, campania?: string) =>
  apiGet<RequerimientoSanitario>(
    `/api/ganaderia/sanidad/requerimiento${ejercicio ? `?ejercicio=${ejercicio}${campania ? `&campania=${encodeURIComponent(campania)}` : ""}` : ""}`);

export const fetchAvisosSanitarios = (ejercicio?: number) =>
  apiGet<{ avisos: AvisoSanitario[] }>(`/api/ganaderia/sanidad/avisos${ejercicio ? `?ejercicio=${ejercicio}` : ""}`);

export const crearFrasco = (body: Record<string, unknown>) =>
  apiPost<{ idFrasco: number }>("/api/ganaderia/sanidad/frascos", body);

export interface AplicacionSanitaria {
  idAplicacion: number;
  fecha: string;
  establecimiento: number;
  idFrasco: number;
  idProducto: number;
  producto: string | null;
  carenciaDias: number | null;
  fuenteCarencia: string | null;
  sinCarencia: boolean;
  nota: string | null;
  anulado: boolean;
  usuario: string | null;
}

export interface HistorialCarenciaItem {
  idHistorial: number;
  idAplicacion: number;
  carenciaDiasAnterior: number | null;
  fuenteCarenciaAnterior: string | null;
  carenciaDiasNueva: number | null;
  fuenteCarenciaNueva: string | null;
  motivo: string;
  usuario: string | null;
  fechaCorreccion: string;
}

export interface CorregirCarenciaInput {
  carenciaDias: number;
  fuenteCarencia: string;
  motivo: string;
}

export interface CorregirCarenciaRespuesta {
  idAplicacion: number;
  idHistorial: number;
  carenciaDiasAnterior: number | null;
  fuenteCarenciaAnterior: string | null;
  carenciaDias: number;
  fuenteCarencia: string;
  motivo: string;
  usuario: string | null;
  fechaCorreccion: string;
}

export const fetchAplicacionesSanitarias = (soloSinCarencia = false) =>
  apiGet<{ items: AplicacionSanitaria[] }>(
    "/api/ganaderia/sanidad/aplicaciones",
    soloSinCarencia ? { soloSinCarencia: "true" } : undefined,
  );

export const corregirCarenciaAplicacion = (idAplicacion: number, body: CorregirCarenciaInput) =>
  apiPut<CorregirCarenciaRespuesta>(`/api/ganaderia/sanidad/aplicaciones/${idAplicacion}/carencia`, body);

export const fetchHistorialCarencia = (idAplicacion: number) =>
  apiGet<{ items: HistorialCarenciaItem[] }>(`/api/ganaderia/sanidad/aplicaciones/${idAplicacion}/carencia/historial`);

export const registrarAplicacion = (body: Record<string, unknown>) =>
  apiPost<{ idAplicacion: number; dosis: number; bajaStock: boolean; recuperoAFacturar?: boolean; carenciaDias?: number | null }>(
    "/api/ganaderia/sanidad/aplicaciones", body);

// ---------- 052 E2 · Conciliación resultado ↔ flujo (FR-023, T080) ----------

export interface DesgloseDeuda {
  vencido: number;
  aVencer: number;
  sinVencimiento: number;
}

export interface PartidaConciliacion {
  concepto: string;
  importe: number;
  origen: string;
}

export interface ConciliacionFlujo {
  ejercicio: string;
  anio: number;
  desde: string;
  hasta: string;
  moneda: MonedaGanaderia;
  valuacion: "confirmada" | "estimada" | "sin_stock";
  partidas: PartidaConciliacion[];
  flujoEsperado: number;
  flujoCentro: number;
  diferencia: number;
  aproximado: boolean;
  desgloseDeudas?: { inicio: DesgloseDeuda; cierre: DesgloseDeuda };
  avisos: string[];
}

export const fetchConciliacionFlujo = (ejercicio?: string | number, moneda: MonedaGanaderia = "ARS") =>
  apiGet<ConciliacionFlujo>("/api/ganaderia/conciliacion-flujo", {
    ejercicio: ejercicio !== undefined ? String(ejercicio) : undefined,
    moneda,
  });

// ---------- 053 · Agenda Sanitaria 2027 (capa de planificación sobre Sanidad) ----------

export type TipoRecorrido = "trabajo" | "aplicacion" | "campania" | "destete";
export type EstadoTarea = "prevista" | "validada" | "aprobada" | "hecha" | "reprogramada" | "pendiente";

export interface EnlaceTarea {
  tipo: TipoRecorrido;
  id: number;
  detalle?: string | null;
}

export interface SeguimientoTarea {
  idSeguimiento: number;
  idObservado: number;
  caravana: string;
  cuig: string | null;
  motivo: string;
  responsable: string | null;
  fechaObjetivo: string | null;
  cerrado: boolean;
  nota: string | null;
}

export interface NecesidadTarea {
  idNecesidad: number;
  concepto: string;
  cantidadEstimada: number | null;
  unidad: string | null;
  nota: string | null;
}

export interface EventoTarea {
  tipo: string;
  estadoAnterior: string | null;
  estadoNuevo: EstadoTarea | null;
  fechaAnterior: string | null;
  fechaNueva: string | null;
  motivo: string | null;
  usuario: string | null;
  fechaAlta: string | null;
}

export interface TareaAgenda {
  idTarea: number;
  tipoRecorrido: TipoRecorrido;
  subtipoTrabajo: string | null;
  titulo: string;
  alcance: "propia" | "terceros";
  idContactoDueno: number | null;
  dueno: string | null;
  idEstablecimiento: number | null;
  establecimiento: string | null;
  idCategoria: number | null;
  categoria: string | null;
  cabezas: number | null;
  instalaciones: string | null;
  ejercicio: number;
  ventanaOficialDesde: string | null;
  ventanaOficialHasta: string | null;
  fechaProgramada: string | null;
  fechaEfectiva: string | null;
  responsable: string;
  estado: EstadoTarea;
  atrasada: boolean;
  recordatorioDias: number;
  identificacionElectronica: boolean;
  constanciaSigsa: string | null;
  fechaPrimerMovimiento?: string | null;
  fechaIdentificacion?: string | null;
  identificarAntesDe?: string | null;
  idTrabajo: number | null;
  idAplicacion: number | null;
  idActa: number | null;
  nota: string | null;
  anulado: boolean;
  enlace: EnlaceTarea | null;
  eventos?: EventoTarea[];
  seguimientos?: SeguimientoTarea[];
  necesidades?: NecesidadTarea[];
}

export interface RecordatorioAgenda {
  idTarea: number;
  titulo: string;
  fechaProgramada: string | null;
  responsable: string;
  atrasada: boolean;
}

export interface AgendaFiltros {
  ejercicio?: number;
  estado?: EstadoTarea;
  tipo?: TipoRecorrido;
  alcance?: "propia" | "terceros";
  incluirAnuladas?: boolean;
}

export const fetchAgenda = (filtros: AgendaFiltros = {}) =>
  apiGet<{ items: TareaAgenda[]; recordatorios: RecordatorioAgenda[] }>("/api/ganaderia/agenda", {
    ejercicio: filtros.ejercicio,
    estado: filtros.estado,
    tipo: filtros.tipo,
    alcance: filtros.alcance,
    incluirAnuladas: filtros.incluirAnuladas ? "true" : undefined,
  });

export const fetchTareaAgenda = (idTarea: number) =>
  apiGet<TareaAgenda>(`/api/ganaderia/agenda/${idTarea}`);

export const crearTareaAgenda = (body: Record<string, unknown>) =>
  apiPost<{ idTarea: number }>("/api/ganaderia/agenda", body);

export const editarTareaAgenda = (idTarea: number, body: Record<string, unknown>) =>
  apiPut<{ idTarea: number }>(`/api/ganaderia/agenda/${idTarea}`, body);

export const cambiarEstadoTarea = (idTarea: number, estado: EstadoTarea, motivo?: string) =>
  apiPost<{ idTarea: number; estado: EstadoTarea }>(`/api/ganaderia/agenda/${idTarea}/estado`,
    { estado, motivo: motivo ?? null });

export const reprogramarTarea = (idTarea: number, fechaNueva: string, motivo: string) =>
  apiPost<{ idTarea: number; fechaProgramada: string }>(`/api/ganaderia/agenda/${idTarea}/reprogramar`,
    { fechaNueva, motivo });

export const cerrarTareaTrabajo = (idTarea: number, body: Record<string, unknown>) =>
  apiPost<{ idTarea: number; estado: EstadoTarea; idTrabajo?: number | null;
    dosis?: number; bajaStock?: boolean; recuperoAFacturar?: boolean; carenciaDias?: number | null }>(
    `/api/ganaderia/agenda/${idTarea}/cerrar`, body);

export const anularTareaAgenda = (idTarea: number, motivo: string) =>
  apiPost<{ idTarea: number; anulado: boolean }>(`/api/ganaderia/agenda/${idTarea}/anular`, { motivo });

export const agregarNecesidadTarea = (idTarea: number, body: Record<string, unknown>) =>
  apiPost<{ idNecesidad: number }>(`/api/ganaderia/agenda/${idTarea}/necesidades`, body);

export const quitarNecesidadTarea = (idTarea: number, idNecesidad: number) =>
  apiDelete(`/api/ganaderia/agenda/${idTarea}/necesidades/${idNecesidad}`);

export const cerrarSeguimientoTarea = (idTarea: number, idSeguimiento: number, nota?: string) =>
  apiPost<{ idSeguimiento: number; cerrado: boolean }>(
    `/api/ganaderia/agenda/${idTarea}/seguimientos/${idSeguimiento}/cerrar`, { motivo: nota ?? null });

// ---------- 053 · Tablero anual de Sanidad 2027 (Corte 1, solo lectura sobre la agenda) ----------

export type ModoTablero = "calendario" | "ganadero";
export type CertezaJornada = "tentativo" | "oficial" | "confirmado";
export type EstadoJornada = "planificada" | "preparada" | "ejecutada_parcial" | "ejecutada" | "cerrada_con_acta";

export interface BurbujaTablero {
  idTarea: number;
  idJornada: number | null;
  titulo: string;
  tipoRecorrido: TipoRecorrido;
  actividad: string;
  certeza: CertezaJornada;
  estado: EstadoTarea;
  estadoJornada?: EstadoJornada | null;
  alcance: "propia" | "terceros";
  dueno: string | null;
  cabezas: number | null;
  cabezasPrevistas?: number | null;
  cabezasPreparadas?: number | null;
  cabezasEjecutadas?: number | null;
  saldoCampania?: number | null;
  actaPendiente?: boolean;
  cantidadIntervenciones?: number;
  responsable: string;
  fechaProgramada: string | null;
  ventanaOficialDesde: string | null;
  ventanaOficialHasta: string | null;
  atrasada: boolean;
}

export interface JornadaDetalle {
  idJornada: number;
  actividad: string;
  titulo: string;
  alcance: "propia" | "terceros";
  dueno: string | null;
  establecimiento: string | null;
  fechaTentativa: string | null;
  certeza: CertezaJornada;
  estadoJornada: EstadoJornada;
  responsable: string;
  instalaciones: string | null;
  cabezasPrevistas: number | null;
  cabezasPreparadas: number | null;
  cabezasEjecutadas: number;
  saldoJornada: number | null;
  saldoCampania: number | null;
  actaPendiente: boolean;
  nota: string | null;
  tareas: {
    idJornadaTarea: number;
    idTarea: number;
    orden: number;
    titulo: string;
    tipoRecorrido: TipoRecorrido;
    estado: EstadoTarea;
    cabezasPrevistas: number | null;
    cabezasPreparadas: number | null;
  }[];
  ejecuciones: {
    idEjecucion: number;
    idTarea: number | null;
    fechaEjecucion: string;
    cabezasEjecutadas: number;
    esParcial: boolean;
    nota: string | null;
    usuario: string | null;
  }[];
  actas: {
    idJornadaActa: number;
    idActa: number;
    cabezasActa: number;
    diferenciaContraPrevistas: number | null;
    diferenciaContraEjecutadas: number | null;
    nota: string | null;
  }[];
}

export const fetchJornadaSanidad = (idJornada: number) =>
  apiGet<JornadaDetalle>(`/api/ganaderia/sanidad/jornadas/${idJornada}`);

export interface MesBanda {
  mes: number;
  jornadas: BurbujaTablero[];
}

export interface FilaBanda {
  actividad: string;
  meses: MesBanda[];
}

export interface AvisoTablero {
  tipo: string;
  texto: string;
  destinatario?: string | null;
  destinatarioClave?: string | null;
  estadoCelular?: string | null;
  etiquetaCelular?: string | null;
  intentosEnvio?: number;
  visibleEnTablero?: boolean;
  requierePedidoManual?: boolean;
  idJornada?: number | null;
  idTarea?: number | null;
  idProducto?: number | null;
  concepto?: string | null;
  faltante?: number | null;
  unidad?: string | null;
  diasHasta?: number | null;
}

export interface PresupuestoItem {
  idNecesidad: number | null;
  idTarea: number | null;
  idProducto: number | null;
  tipo: "insumo" | "honorario";
  concepto: string;
  cabezas: number | null;
  dosisPorCabeza: number | null;
  cantidadPrevista: number | null;
  unidad: string | null;
  formula: string | null;
  precioReferencia: number | null;
  moneda: string | null;
  fuentePrecio: string | null;
  costoEstimado: number | null;
  esEstimado: boolean;
  stockDisponible: number | null;
  faltante: number | null;
  datosPendientes: string[];
}

export interface ComparacionMonedaJornada {
  moneda: string;
  estimado: number | null;
  real: number | null;
  diferencia: number | null;
  insumosEstimado: number | null;
  honorariosEstimado: number | null;
  insumosReal: number | null;
  honorariosReal: number | null;
}

export interface FaltanteInsumo {
  idJornada: number | null;
  idTarea: number | null;
  idProducto: number | null;
  concepto: string;
  cantidadPrevista: number | null;
  stockDisponible: number | null;
  faltante: number;
  unidad: string | null;
  precioReferencia: number | null;
  moneda: string | null;
  subtotalFaltanteEstimado: number | null;
  diasHasta: number | null;
  enVentanaAviso: boolean;
  tituloJornada: string;
  actividad: string;
  fechaProgramada: string | null;
}

export interface PresupuestoJornada {
  idJornada: number | null;
  idTarea: number | null;
  titulo: string;
  actividad: string;
  alcance: "propia" | "terceros";
  dueno: string | null;
  fechaProgramada: string | null;
  diasHasta: number | null;
  enVentana10Dias: boolean;
  cabezasPrevistas: number | null;
  items: PresupuestoItem[];
  estimadoPorMoneda: Record<string, number>;
  realPorMoneda: Record<string, number>;
  estadoCostoReal: "verificado" | "parcial" | "pendiente";
  motivosCostoRealPendiente: string[];
  comparacionPorMoneda: ComparacionMonedaJornada[];
  faltantes: FaltanteInsumo[];
  datosPendientes: string[];
}

export interface TotalesMonedaPresupuesto {
  estimado: number;
  real: number;
  insumosEstimado: number;
  honorariosEstimado: number;
  insumosReal: number;
  honorariosReal: number;
}

export interface ResumenAnualPresupuesto {
  monedas: string[];
  propia: Record<string, TotalesMonedaPresupuesto>;
  terceros: Record<string, TotalesMonedaPresupuesto>;
  totalGeneral: Record<string, TotalesMonedaPresupuesto>;
  jornadasConDatosPendientes: number;
  jornadasConCostoRealPendiente: number;
}

export interface PresupuestoTablero {
  resumenAnual: ResumenAnualPresupuesto;
  cantidadFaltantesVentana: number;
  jornadas: PresupuestoJornada[];
}

export interface PedidoManualRespuesta {
  estado: string;
  generadoPor: string | null;
  fechaGeneracion: string;
  idJornada: number | null;
  idTarea: number | null;
  items: {
    idProducto: number | null;
    concepto: string;
    cantidad: number;
    unidad: string | null;
    precioReferencia: number | null;
    moneda: string | null;
    subtotalEstimado: number | null;
  }[];
  totalesEstimadosPorMoneda: Record<string, number>;
  textoResumen: string;
  nota: string | null;
  constanciaRegistrada: boolean;
  creoCompra: boolean;
  envioComunicacion: boolean;
}

export interface TableroSanidad {
  ejercicio: number;
  modo: ModoTablero;
  alcance: "propia" | "terceros" | null;
  hoy: string;
  panorama: { ahora: BurbujaTablero[]; proximo: BurbujaTablero[]; atrasado: BurbujaTablero[] };
  banda: FilaBanda[];
  porUbicar: BurbujaTablero[];
  avisos: AvisoTablero[];
  presupuesto?: PresupuestoTablero | null;
}

export const fetchTableroSanidad = (ejercicio: number, modo: ModoTablero = "calendario",
                                   alcance?: "propia" | "terceros", idEstablecimiento?: number) =>
  apiGet<TableroSanidad>("/api/ganaderia/sanidad/tablero", { ejercicio, modo, alcance, idEstablecimiento });

export const generarPedidoManualSanidad = (body: {
  idJornada?: number | null;
  idTarea?: number | null;
  ejercicio?: number;
  items?: { concepto: string; cantidad: number; unidad?: string | null; idProducto?: number | null }[];
  nota?: string | null;
  registrarConstancia?: boolean;
}) => apiPost<PedidoManualRespuesta>("/api/ganaderia/sanidad/pedidos", body);

export interface PushConfigSanidad {
  disponible: boolean;
  publicKey: string | null;
  suscripto: boolean;
  dispositivosActivos: number;
}

export const fetchPushConfigSanidad = () =>
  apiGet<PushConfigSanidad>("/api/ganaderia/sanidad/notificaciones/push/config");

export const suscribirPushSanidad = (body: {
  endpoint: string;
  p256dh: string;
  auth: string;
  dispositivoLabel?: string;
}) => apiPost<{ idSuscripcion: number; activa: boolean; consentimientoVerificado: boolean }>(
  "/api/ganaderia/sanidad/notificaciones/push/suscripcion",
  body,
);

export const desuscribirPushSanidad = (endpoint?: string) =>
  apiPost<{ dispositivosActivos: number; consentimientoRevocado: boolean }>(
    "/api/ganaderia/sanidad/notificaciones/push/desuscribir",
    endpoint ? { endpoint } : {},
  );
