/** Estimador de costo de implantación (054). Lectura sobre WC salvo guardar/borrar fotos. */
import { API_BASE_URL, apiGet, apiPost } from "@/services/apiClient";

export interface CultivoPlantilla { idCultivo: number; cultivo: string; asegurable: boolean }
export interface CampaniaCultivo { idCampania: number; campania: string }

export interface BloqueResumen { codigo: string; nombre: string; dolares: number; dolaresHa: number }
export interface FilaAvance {
  codigo: string; etapa: string; momento: string; tipo: string; estado: string; estadoTexto: string;
  haHechas: number; haFaltantes: number; evidencia: string; disparador: string | null; costoHecho: number; costoPendiente: number;
}
export interface FilaCosto {
  bloque: string; bloqueNombre: string; rubro: string; descripcion: string; superficie: number | null;
  dolares: number | null; dolaresHa: number | null; origen: string; suma: boolean;
}
export interface FilaPendiente {
  etapa: string; superficie: number | null; dolaresHa: number | null; dolares: number | null; suma: boolean; origen: string;
  referencias?: { campania: string; dolaresHa: number | null; ocurrio: boolean }[];
}
export interface Informe {
  encabezado: {
    establecimiento: string; titulo: string; cultivo: string; campania: string; fechaCorte: string; superficie: number;
    baseSuperficie: string; cotizacion: number | null; fechaCotizacion: string | null; asegurable: boolean; emitido: string;
  };
  resumen: { total: number; totalHa: number; bloques: BloqueResumen[]; incluyeCondicionales: boolean; campaniasReferencia: string[] };
  avance: FilaAvance[];
  fueraDePlantilla: { orden: number; fecha: string; labor: string; superficie: number; costo: number }[];
  costos: FilaCosto[];
  informativos: FilaCosto[];
  pendiente: FilaPendiente[];
  notas: string[];
  nombreArchivo: string;
}
export interface FotoGuardada { idFoto: number; idCultivo: number; idCampania: number; fechaCorte: string; total: number; totalHa: number | null; usuario: string | null; fechaGuardado: string; comentario: string | null }

export interface ParametrosInforme { idFoto?: number; idCultivo?: number; idCampania?: number; fechaCorte?: string; incluirCondicionales?: boolean }

function query(p: ParametrosInforme): string {
  const q = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") q.set(k, String(v)); });
  return q.toString();
}

export const fetchCultivos = () => apiGet<CultivoPlantilla[]>("/api/estimador-costos/cultivos");
export const fetchCampanias = (idCultivo: number) => apiGet<CampaniaCultivo[]>(`/api/estimador-costos/campanias?idCultivo=${idCultivo}`);
export const fetchInforme = (p: ParametrosInforme) => apiGet<Informe>(`/api/estimador-costos/informe?${query(p)}`);
export const fetchFotos = (idCultivo: number, idCampania: number) =>
  apiGet<FotoGuardada[]>(`/api/estimador-costos/fotos?idCultivo=${idCultivo}&idCampania=${idCampania}`);
export const guardarFoto = (body: { idCultivo: number; idCampania: number; fechaCorte?: string; incluirCondicionales: boolean; comentario?: string }) =>
  apiPost<{ idFoto: number }>("/api/estimador-costos/fotos", body);
export async function borrarFoto(idFoto: number): Promise<void> {
  const r = await fetch(new URL(`/api/estimador-costos/fotos/${idFoto}`, API_BASE_URL).toString(), { method: "DELETE", credentials: "include" });
  if (!r.ok) throw new Error("No se pudo borrar la foto");
}
export const urlDescarga = (ext: "pdf" | "xlsx", p: ParametrosInforme) =>
  new URL(`/api/estimador-costos/informe.${ext}?${query(p)}`, API_BASE_URL).toString();
/** Versión para aseguradora (lotes a asegurar, formato del plano del girasol 26/27). */
export const urlAseguradora = (p: ParametrosInforme) =>
  new URL(`/api/estimador-costos/aseguradora.pdf?${query(p)}`, API_BASE_URL).toString();
export const urlInforme = (p: ParametrosInforme) => `/informes/estimador-costos?${query(p)}`;
