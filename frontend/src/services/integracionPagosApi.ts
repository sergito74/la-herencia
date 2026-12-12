import { apiGet, apiPost } from './apiClient';

/** 056: casos que el sistema no pudo resolver solo al conciliar; se muestran en el renglón del extracto. */
export interface CasoParaDecidir {
  idPropagacion: number; idMovimiento: number; estado: 'Pendiente' | 'Propuesta'; motivo: string | null;
  efectos: { efectoTexto: string }[];
}

const base = '/api/integracion-pagos';
export const listarParaDecidir = (medio: string) => apiGet<{ items: CasoParaDecidir[] }>(`${base}/para-decidir?medio=${medio}`);
export const confirmarPropuesta = (id: number) => apiPost<unknown>(`${base}/propagaciones/${id}/confirmar`, {});
export const reintentarPendiente = (id: number) => apiPost<{ estado: string }>(`${base}/propagaciones/${id}/reintentar`, {});
