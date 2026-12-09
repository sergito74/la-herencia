/**
 * Documentos nuevos (043): lo que el sistema incorporó solo (portales y mails) y falta revisar.
 * Contrato en specs/043-rutina-documentos-nuevos/contracts/api.md.
 */

import { apiGet, apiPost } from "@/services/apiClient";
import type { LineaInput, MonedaCompra, TipoComprobante, TipoDocumentoCompra } from "@/services/comprasApi";

const BASE = "/api/documentos-nuevos";

export type ModuloAviso = "compras" | "impuestos" | "ventas" | "granos" | "tesoreria" | "cuentas_corrientes" | "sin_clasificar" | "pagos" | "ganaderia" | "remitos";

export interface ResumenNuevos {
  pagos: number;
  compras: number;
  impuestos: number;
  ventas: number;
  granos: number;
  tesoreria: number;
  cuentasCorrientes: number;
  sinClasificar: number;
  remitos?: number;
  total: number;
  ganaderia?: number;
}

export interface RenglonNuevo {
  detalle: string | null;
  rubro: string | null;
  centroCosto: string | null;
  importe: number | null;
  iva: number | null;
}

export interface DocumentoNuevo {
  idDocumentoNuevo: number;
  origen: string;
  origenDetalle: string | null;
  tipo: string;
  modulo: ModuloAviso;
  estado: "cargado_solo" | "para_cargar";
  motivo: string | null;
  contacto: string | null;
  idContacto: number | null;
  fecha: string | null;
  numero: string | null;
  total: number | null;
  archivo: string;
  ruta: string;
  idRegistro: number | null;
  enlace: string | null;
  renglones: RenglonNuevo[] | null;
}

export interface PrefillCompraDocumento {
  idContacto: number;
  proveedorNombre: string;
  tipoDocumento: TipoDocumentoCompra;
  tipo: TipoComprobante;
  numeroDocumento: string;
  fecha: string;
  moneda: MonedaCompra;
  tipoDeCambio: number;
  lineas: (Pick<LineaInput, "productoServicio" | "cantidad" | "precioUnitario" | "iva" | "unidad"> & {
    rubro: string;
    centroCosto: string;
    destino: string;
    campania: string;
  })[];
  total: number;
  condicionVenta: "Contado" | "Cuenta Corriente";
  vencimientoPago: string;
  /** De dónde salió el reparto entre cultivos (última factura o plan agrícola). */
  origenReparto?: string | null;
}

export type AlcanceRutina = "documentos" | "portales";

export interface CorridaRutina {
    inicio: string | null;
    fin: string | null;
    estado: "en_curso" | "ok" | "con_problemas" | "incompleta";
    alcance: AlcanceRutina | "todo";
    cuentasCorridas: number;
    cuentasConProblemas: number;
    mailsLeidos: number;
    documentosNuevos: number;
    cargadosSolos: number;
    paraCargarAMano: number;
    mensaje: string | null;
}

export interface EstadoRutina {
  proxima: string | null;
  activa: boolean;
  ultimaDocumentos: CorridaRutina | null;
  ultimaPortales: CorridaRutina | null;
  pedidos: string[];
  ultima: CorridaRutina | null;
}

export const ETIQUETA_MODULO: Record<ModuloAviso, string> = {
  pagos: "Pagos y recibos",
  compras: "Compras",
  impuestos: "Impuestos y retenciones",
  ventas: "Ventas de hacienda",
  granos: "Ventas de granos",
  tesoreria: "Tesorería",
  cuentas_corrientes: "Cuentas corrientes",
  sin_clasificar: "Sin clasificar",
  ganaderia: "Ganadería (veterinario, sanidad, liquidaciones)",
  remitos: "Remitos",
};

export const getResumenNuevos = () => apiGet<ResumenNuevos>(`${BASE}/resumen`);
export const getNuevos = (modulo: ModuloAviso, limite = 50, desde = 0) =>
  apiGet<{ items: DocumentoNuevo[]; total: number }>(`${BASE}/`, { modulo, limite, desde });
export const getPrefillCompra = (id: number) => apiGet<PrefillCompraDocumento | null>(`${BASE}/${id}/prefill-compra`);
export const marcarNuevoRevisado = (id: number) => apiPost<{ ok: boolean }>(`${BASE}/${id}/revisado`, {});
/** 24/11/2026: el comprobante ya estaba cargado y el sistema no lo encontró solo. */
export const yaCargadoNuevo = (id: number) => apiPost<{ ok: boolean }>(`${BASE}/${id}/ya-cargado`, {});
export const descartarNuevo = (id: number, motivo: string) =>
  apiPost<{ ok: boolean }>(`${BASE}/${id}/descartar`, { motivo });
export const moverNuevo = (id: number, modulo: ModuloAviso) =>
  apiPost<DocumentoNuevo>(`${BASE}/${id}/modulo`, { modulo });
export const getEstadoRutina = () => apiGet<EstadoRutina>(`${BASE}/rutina`);
export const ejecutarRutina = (alcance: AlcanceRutina) =>
  apiPost<{ ok: boolean }>(`${BASE}/rutina/ejecutar?alcance=${alcance}`, {});
