import { API_BASE_URL, apiGet, apiPost } from "./apiClient";

export interface EstadoWhatsapp {
  copia?: string; fechaCopia?: string; descifrada?: string; mensajes?: number;
  copiaDisponible: string | null; fechaCopiaDisponible: string | null; hayBase: boolean; desactualizada: boolean; agendaDisponible: string | null;
}
export interface ChatWhatsapp { id: number; nombre: string; grupo: boolean; ultimo: string | null; mensajes: number; archivos: number }
export interface MensajeWhatsapp {
  id: number; chat: number; chatNombre: string; fecha: string | null; deMi: boolean; remitente: string; tipo: string;
  texto: string | null; archivo: { nombre: string | null; mime: string | null; tamano: number | null; disponible: boolean } | null;
}

export const fetchEstadoWhatsapp = () => apiGet<EstadoWhatsapp>("/api/whatsapp/estado");
export const actualizarWhatsapp = () => apiPost<EstadoWhatsapp>("/api/whatsapp/actualizar", {});
export const fetchChatsWhatsapp = () => apiGet<ChatWhatsapp[]>("/api/whatsapp/chats");
export const fetchMensajesWhatsapp = (idChat: number, antes?: number, soloArchivos = false) =>
  apiGet<MensajeWhatsapp[]>(`/api/whatsapp/chats/${idChat}/mensajes`, { antes, soloArchivos: String(soloArchivos) });
export const buscarWhatsapp = (texto: string, idChat?: number) => apiGet<MensajeWhatsapp[]>("/api/whatsapp/buscar", { texto, idChat });
export const urlArchivoWhatsapp = (idMensaje: number) => new URL(`/api/whatsapp/archivo/${idMensaje}`, API_BASE_URL).toString();
