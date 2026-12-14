/**
 * Typed client for /api/cuentas-socios (021 — cuentas corrientes de
 * socios/directores y condominio). Ver specs/021-cuentas-socios/contracts/api.md.
 */

import { apiGet, apiPost, apiPut } from "@/services/apiClient";

export interface CompraParticularCandidata {
  idCompra: number;
  fecha: string;
  proveedor: string | null;
  numeroDocumento: string | null;
  importePersonal: number;
}

export interface MovimientoCuentaSocio {
  conciliacionPendiente?: boolean;
  idMovimiento: number;
  tipo: "AsignacionGasto" | "Devolucion";
  importe: number;
  importeUSD: number;
  importeKgCarne: number;
  fecha: string;
  origen: string | null;
  idOrigen: number | null;
  proveedorOrigen: string | null;
  pagadoA?: string | null;
  comprobante?: string | null;
  numeroDocumentoOrigen: string | null;
  medio: string | null;
  motivo: string | null;
  usuario: string;
  anulada: boolean;
  motivoAnulacion: string | null;
  huerfano: boolean;
  /** Operación de caja (038) que generó el movimiento: se corrige/anula desde la caja. */
  idOperacionCaja?: number | null;
  /** Asiento manual o de planilla: se puede editar (anula y reemplaza). */
  editable?: boolean;
}

/** Deuda actualizada como la planilla Cajas Giamigli: kg × novillo + US$ ×
 * dólar de hoy; el mutuo en dólares va aparte. Positivo: el socio debe. */
export interface DeudaActualizada {
  kgCarne: number;
  dolares: number;
  valorKgCarne: number;
  valorDolares: number;
  deudaActualizada: number;
  mutuoUSD: number;
  mutuoPesos: number;
  novillo: number;
  fechaNovillo: string | null;
  dolar: number;
  fechaDolar: string | null;
}

export interface SocioConSaldo {
  idSocio: number;
  nombre: string;
  saldo: number;
  actualizada: DeudaActualizada | null;
  /** 18/11/2026: cuentas propias del socio desde las que paga gastos de Giamigli (más "Efectivo del socio"). */
  medios?: string[];
}

export interface DetalleSocio {
  idSocio: number;
  nombre: string;
  saldo: number;
  saldoUSD: number;
  saldoKgCarne: number;
  actualizada: DeudaActualizada | null;
  movimientos: MovimientoCuentaSocio[];
}

export function fetchSocios(): Promise<{ socios: SocioConSaldo[] }> {
  return apiGet<{ socios: SocioConSaldo[] }>("/api/cuentas-socios");
}

export function fetchComprasParticularesCandidatas(proveedor?: string): Promise<{ compras: CompraParticularCandidata[] }> {
  return apiGet<{ compras: CompraParticularCandidata[] }>("/api/cuentas-socios/compras-particulares-candidatas", {
    proveedor,
  });
}

export function fetchDetalleSocio(idSocio: number): Promise<DetalleSocio> {
  return apiGet<DetalleSocio>(`/api/cuentas-socios/${idSocio}/movimientos`);
}

export function asignarGasto(idSocio: number, idCompra: number, motivo?: string): Promise<MovimientoCuentaSocio> {
  return apiPost<MovimientoCuentaSocio>(`/api/cuentas-socios/${idSocio}/asignar-gasto`, {
    idCompra,
    motivo: motivo || null,
  });
}

export function anularMovimiento(idMovimiento: number, motivo: string): Promise<MovimientoCuentaSocio> {
  return apiPost<MovimientoCuentaSocio>(`/api/cuentas-socios/movimientos/${idMovimiento}/anular`, { motivo });
}

/** Gasto de Giamigli pagado por el socio: a favor del socio y crédito en la cuenta del proveedor, en un paso. */
export function registrarPagoProveedor(
  idSocio: number,
  params: { idContacto: number; importe: number; fecha: string; medio: string | null; motivo: string;
    comprobantes: { tipoDocumento: string; idDocumento: number; importe: number }[] }
): Promise<MovimientoCuentaSocio> {
  return apiPost<MovimientoCuentaSocio>(`/api/cuentas-socios/${idSocio}/pago-proveedor`, params);
}

export interface ComprobantePendiente {
  tipoDocumento: string;
  idDocumento: number;
  fecha: string;
  descripcion: string;
  numero: string;
  total: number;
  saldo: number;
  posiblePagoSocio: boolean;
}

export function fetchComprobantesPendientes(idContacto: number): Promise<ComprobantePendiente[]> {
  return apiGet<ComprobantePendiente[]>("/api/cuentas-socios/comprobantes-pendientes", { idContacto });
}

export function registrarDevolucion(
  idSocio: number,
  params: { importe: number; fecha: string; medio: string; motivo: string }
): Promise<MovimientoCuentaSocio> {
  return apiPost<MovimientoCuentaSocio>(`/api/cuentas-socios/${idSocio}/devolucion`, params);
}

/** Asiento manual (Debe: el socio debe · Haber: a favor del socio), valuado en kg INMAG / US$ a la fecha. */
export interface AsientoSocioInput {
  lado: "debe" | "haber";
  importe: number;
  fecha: string;
  medio?: string | null;
  motivo: string;
}

export function registrarAsiento(idSocio: number, body: AsientoSocioInput): Promise<MovimientoCuentaSocio> {
  return apiPost<MovimientoCuentaSocio>(`/api/cuentas-socios/${idSocio}/asientos`, body);
}

/** Editar = anula el asiento y crea el corregido (queda en el historial). Solo asientos manuales/de planilla. */
export function editarAsiento(idMovimiento: number, body: AsientoSocioInput): Promise<MovimientoCuentaSocio> {
  return apiPut<MovimientoCuentaSocio>(`/api/cuentas-socios/movimientos/${idMovimiento}`, body);
}

export interface ControlBancoSocio {
  idContacto: number | null;
  banco: number;
  conAsiento: number;
  sinAsiento: { fecha: string; origen: string; idOrigen: number; documento: string; importe: number; sentido: string }[];
  /** Transferencias al socio que son su retiro de lo aportado por el Condominio: el asiento está en la cuenta del Condominio. */
  enCuentaCondominio: { fecha: string; importe: number; asiento: string; diferencia: number }[];
}

/** Movimientos de banco del contacto del socio que no tienen su asiento en la cuenta de socio. */
export function fetchControlBanco(idSocio: number): Promise<ControlBancoSocio> {
  return apiGet<ControlBancoSocio>(`/api/cuentas-socios/${idSocio}/control-banco`);
}
