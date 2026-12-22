/** Entregas de granos leídas de los portales de los acopiadores (058). */
import { apiGet, apiPatch, apiPost } from "@/services/apiClient";

export interface EntregaRevision {
  id: number;
  acopiador: string;
  fecha: string;
  ctg: string;
  nroCartaPorte: string | null;
  grano: string;
  kgBruto: number | null;
  kgDescarga: number | null;
  kgNeto: number;
  planta: string | null;
  idCampania: number | null;
  campania: string | null;
  idCultivo: number | null;
  cultivo: string | null;
  sinImputar: boolean;
  vinculada: boolean;
  sinNetoConMermas: boolean;
  estado: "nueva" | "revisada" | "quitada" | "anulada_portal";
}

export interface OpcionesImputacion {
  campanias: { id: number; nombre: string }[];
  cultivos: { id: number; nombre: string }[];
  campaniaActual: number | null;
}

export const fetchRevision = (estado: "nueva" | "todas") =>
  apiGet<EntregaRevision[]>(`/api/entregas-granos/revision?estado=${estado}`);
export const fetchOpciones = () => apiGet<OpcionesImputacion>("/api/entregas-granos/opciones");
export const cambiarImputacion = (id: number, cambio: { idCampania?: number; idCultivo?: number }) =>
  apiPatch<{ ok: boolean }>(`/api/entregas-granos/entregas/${id}`, cambio);
export const confirmarEntrega = (id: number) => apiPost<{ ok: boolean }>(`/api/entregas-granos/entregas/${id}/confirmar`, {});
export const quitarEntrega = (id: number) => apiPost<{ ok: boolean }>(`/api/entregas-granos/entregas/${id}/quitar`, {});
export const leerPortales = () => apiPost<{ encolados: number[] }>("/api/entregas-granos/lecturas", {});

export interface SaldoAcopio {
  acopiador: string;
  idGrano: number;
  grano: string;
  kgEntregados: number;
  kgLiquidados: number;
  saldo: number;
  excedido: boolean;
}

export interface DetalleAcopio {
  entregas: { id: number; fecha: string; ctg: string | null; kg: number; destino: string | null; manual: boolean }[];
  liquidaciones: { idVenta: number; fecha: string; numero: string | null; kg: number }[];
}

export const fetchAcopio = (idCampania: number) =>
  apiGet<SaldoAcopio[]>(`/api/entregas-granos/acopio?idCampania=${idCampania}`);
export const fetchDetalleAcopio = (acopiador: string, idGrano: number, idCampania: number) =>
  apiGet<DetalleAcopio>(`/api/entregas-granos/acopio/detalle?acopiador=${acopiador}&idGrano=${idGrano}&idCampania=${idCampania}`);
