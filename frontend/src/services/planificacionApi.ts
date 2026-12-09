/**
 * Planificación Agrícola: qué lote se destina a qué Cultivo/Campaña, según lo
 * definido con los asesores. Escribe exclusivamente contra `WC`.
 */

import { apiDelete, apiGet, apiPost, apiPut } from "@/services/apiClient";

export interface PlanAgricolaItem {
  idPlanAgricola: number;
  idLote: number;
  numeroLote: string | null;
  superficie: number | null;
  idCultivo: number;
  cultivo: string | null;
  idCampania: number;
  campania: string | null;
  /** El lote entra en el seguimiento de cultivos del Fideicomiso La Esperanza (su factura se reparte por estos lotes). */
  seguimiento: boolean;
}

export const fetchPlanAgricola = (idCampania?: number | null) =>
  apiGet<PlanAgricolaItem[]>("/api/planificacion", { idCampania: idCampania ?? undefined });

export const crearPlanAgricola = (datos: { idLote: number; idCultivo: number; idCampania: number }) =>
  apiPost<{ idPlanAgricola: number }>("/api/planificacion", datos);

export const eliminarPlanAgricola = (idPlanAgricola: number) => apiDelete(`/api/planificacion/${idPlanAgricola}`);


export const marcarSeguimientoPlan = (idPlanAgricola: number, activo: boolean) =>
  apiPut<void>(`/api/planificacion/${idPlanAgricola}/seguimiento`, { activo });
