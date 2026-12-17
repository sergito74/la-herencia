"use client";

import { useQueryClient, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import {
  anularMovimiento,
  fetchDetalleSocio,
  registrarDevolucion,
  type MovimientoCuentaSocio,
} from "@/services/cuentasSociosApi";
import { urlDocumentoLocal } from "@/services/comprasApi";
import { AsignarGastoForm } from "@/components/cuentas-socios/AsignarGastoForm";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { useAuth } from "@/components/auth/AuthContext";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { AsientoSocioForm } from "./AsientoSocioForm";
import { EfectivoSocioForm } from "./EfectivoSocioForm";
import { PagoProveedorSocioForm } from "./PagoProveedorSocioForm";
import { ControlBancoSocio } from "./ControlBancoSocio";
import { ApiError } from "@/services/apiClient";
import { DataTable, type DataTableColumn, type FilaAccion, type SortState } from "@/components/ui/DataTable";
import { filterInputClass } from "@/components/ui/FilterBar";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { MoneyInput } from "@/components/ui/MoneyInput";
import { useToast } from "@/components/ui/Toast";
import { formatCantidad, formatMoneda, formatFecha } from "@/lib/format";

const MEDIOS_DEVOLUCION = ["Transferencia", "Efectivo", "Cheque", "Otro"];

/** De dónde sale el movimiento, en palabras (nunca el nombre interno del origen). */
const ORIGENES: Record<string, string> = {
  Galicia: "Débito Galicia",
  "Banco Nacion": "Débito Banco Nación",
  BNACondominio036: "Débito Banco Nación (Condominio)",
  PagosEfectivo: "Pago en efectivo",
  TarjetaLineaConsumo: "Consumo con tarjeta",
  ImpuestoParticular: "Impuesto particular",
  Caja038: "Caja de efectivo",
  CanjeSocio: "Canje de efectivo",
  CajaGiamigli036: "Caja de efectivo",
  CondominioHist036: "Condominio LSC",
  Mutuo2018: "Mutuo 2018",
  PagoBalance2025: "Pago balance 2025",
  ArcaGaliciaLucy036: "Débito Galicia personal",
  // Vínculo documental (10/11/2026): el socio pagó un gasto de Giamigli; apunta al comprobante, no mueve cuentas.
  Impuestos: "Pagó el socio · obligación de impuesto",
  Remuneraciones: "Pagó el socio · recibo de sueldo",
  Compras: "Pagó el socio · factura de compra",
  MercadoPago: "Mercado Pago Giamigli",
  TrabajosEventuales: "Pagó el socio · trabajo eventual",
};

/** Origen del movimiento, en una segunda línea chica debajo del concepto. */
function origenTexto(m: MovimientoCuentaSocio): string {
  if (m.huerfano) return "Compra particular (ya no existe)";
  if (m.origen === "CompraParticular")
    return `Compra particular · ${m.proveedorOrigen ?? "sin proveedor"}${m.numeroDocumentoOrigen ? ` — ${m.numeroDocumentoOrigen}` : ""}`;
  if (m.pagadoA && (!m.origen || !ORIGENES[m.origen]?.startsWith("Pagó el socio")))
    return `Pagó el socio · ${m.pagadoA}${m.medio ? ` · ${m.medio}` : ""}`;
  const base = m.origen ? ORIGENES[m.origen] ?? "Otro origen" : m.tipo === "Devolucion" ? "Devolución" : "Asiento manual";
  return m.medio && !base.includes(m.medio) ? `${base} · ${m.medio}` : base;
}

const debe = (m: MovimientoCuentaSocio) => m.tipo === "AsignacionGasto";
const vacio = "";

/** Cuenta corriente de un socio: saldo + movimientos (021 US2), con
 * anulación en un paso (US1/US3) y registro de devoluciones (US3). Un
 * saldo positivo significa que el socio le debe a la empresa. */
export function CuentaSocio({ idSocio }: { idSocio: number }) {
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const queryKey = ["cuenta-socio", idSocio];

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey,
    queryFn: () => fetchDetalleSocio(idSocio),
  });

  const [mostrarDevolucion, setMostrarDevolucion] = useState(false);
  const [drawer, setDrawer] = useState<null | "asiento" | "efectivo" | "pago" | MovimientoCuentaSocio>(null);
  const [buscar, setBuscar] = useState("");
  const [anio, setAnio] = useState("");
  const [verAnulados, setVerAnulados] = useState(false);
  const [orden, setOrden] = useState<SortState>({ key: "fecha", direction: "desc" });
  const [page, setPage] = useState(1);
  const { usuario } = useAuth();
  const soloLectura = usuario?.rol === "Lectura";
  const [importe, setImporte] = useState(0);
  const [fecha, setFecha] = useState(() => new Date().toISOString().slice(0, 10));
  const [medio, setMedio] = useState(MEDIOS_DEVOLUCION[0]);
  const [motivo, setMotivo] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function recargar() {
    await queryClient.invalidateQueries({ queryKey });
    await queryClient.invalidateQueries({ queryKey: ["cuentas-socios"] });
  }

  async function anular(m: MovimientoCuentaSocio) {
    const motivoAnulacion = window.prompt("Motivo de la anulación:");
    if (!motivoAnulacion) return;
    try {
      await anularMovimiento(m.idMovimiento, motivoAnulacion);
      showToast("Movimiento anulado.", "success");
      await recargar();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "Error al anular el movimiento.", "danger");
    }
  }

  async function confirmarDevolucion() {
    setError(null);
    if (importe <= 0) {
      setError("El importe debe ser mayor a $0.");
      return;
    }
    if (!motivo.trim()) {
      setError("El motivo es obligatorio.");
      return;
    }
    setGuardando(true);
    try {
      await registrarDevolucion(idSocio, { importe, fecha, medio, motivo });
      showToast("Devolución registrada.", "success");
      setMostrarDevolucion(false);
      setImporte(0);
      setMotivo("");
      await recargar();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Error al registrar la devolución.");
    } finally {
      setGuardando(false);
    }
  }

  // Saldo acumulado (kg y US$) en orden cronológico; no depende del filtro ni del orden de la tabla.
  const saldos = new Map<number, { kg: number; usd: number; pesos: number }>();
  {
    let kg = 0, usd = 0, ps = 0;
    for (const m of data?.movimientos ?? []) {
      if (!m.anulada) {
        const signo = debe(m) ? 1 : -1;
        kg += signo * (m.importeKgCarne ?? 0);
        usd += signo * (m.importeUSD ?? 0);
        ps += signo * (m.importe ?? 0);
      }
      saldos.set(m.idMovimiento, { kg, usd, pesos: ps });
    }
  }
  const celda = (m: MovimientoCuentaSocio, enDebe: boolean, v: number | null | undefined, formato: (v: number) => string) =>
    enDebe === debe(m) && v ? <span className="text-ink-secondary">{formato(v)}</span> : vacio;
  const saldoCelda = (m: MovimientoCuentaSocio, v: number | undefined, formato: (v: number) => string) =>
    m.anulada ? "—" : <span className="font-medium text-ink-primary">{formato(v ?? 0)}</span>;
  const pesos = (v: number) => formatMoneda(v);
  const dolares = (v: number) => formatMoneda(v, "Dolares");
  const kilos = (v: number) => `${formatCantidad(v)} kg`;
  const num = { align: "right" as const, numeric: true };

  // 17/12/2026: mismo formato que las cajas: una línea por fila, Debe/Haber/Saldo por unidad y acciones en el menú "⋯".
  const columns: DataTableColumn<MovimientoCuentaSocio>[] = [
    { key: "fecha", header: "Fecha", width: "w-[6rem]", numeric: true, sortValue: (m) => m.fecha, render: (m) => formatFecha(m.fecha) },
    {
      key: "concepto", header: "Concepto",
      render: (m) => {
        const origen = origenTexto(m);
        return (
          <span className="flex min-w-0 items-center gap-2" title={[m.motivo, origen, m.usuario ? `Cargado por ${m.usuario}` : ""].filter(Boolean).join(" · ")}>
            <span className="truncate">{m.motivo ?? ""}</span>
            <span className={`truncate text-xs ${m.huerfano ? "text-status-danger" : "text-ink-muted"}`}>{origen}</span>
            {m.conciliacionPendiente && <span className="shrink-0 text-xs text-status-warning" title="Pendiente de conciliar con el banco">● sin conciliar</span>}
          </span>
        );
      },
    },
    { key: "debe", header: "Debe $", width: "w-[7.5rem]", ...num, render: (m) => celda(m, true, m.importe, pesos) },
    { key: "haber", header: "Haber $", width: "w-[7.5rem]", ...num, render: (m) => celda(m, false, m.importe, pesos) },
    { key: "saldo", header: "Saldo $", width: "w-[8rem]", ...num, render: (m) => saldoCelda(m, saldos.get(m.idMovimiento)?.pesos, pesos) },
    { key: "debeUSD", header: "Debe US$", width: "w-[6.5rem]", ...num, render: (m) => celda(m, true, m.importeUSD, dolares) },
    { key: "haberUSD", header: "Haber US$", width: "w-[6.5rem]", ...num, render: (m) => celda(m, false, m.importeUSD, dolares) },
    { key: "saldoUSD", header: "Saldo US$", width: "w-[7.5rem]", ...num, render: (m) => saldoCelda(m, saldos.get(m.idMovimiento)?.usd, dolares) },
    { key: "debeKg", header: "Debe kg", width: "w-[6rem]", ...num, render: (m) => celda(m, true, m.importeKgCarne, kilos) },
    { key: "haberKg", header: "Haber kg", width: "w-[6rem]", ...num, render: (m) => celda(m, false, m.importeKgCarne, kilos) },
    { key: "saldoKg", header: "Saldo kg", width: "w-[7rem]", ...num, render: (m) => saldoCelda(m, saldos.get(m.idMovimiento)?.kg, kilos) },
  ];
  const acciones = (m: MovimientoCuentaSocio): FilaAccion[] => [
    ...(m.comprobante ? [{ label: "Ver comprobante", href: urlDocumentoLocal(m.comprobante) }] : []),
    ...(m.anulada ? [] : m.idOperacionCaja ? [{ label: "Corregir desde la caja", href: "/finanzas/cajas" }]
      : soloLectura ? [] : [
        ...(m.editable ? [{ label: "Editar", onClick: () => setDrawer(m) }] : []),
        { label: "Anular", onClick: () => anular(m), peligro: true },
      ]),
  ];
  const filtrados = (data?.movimientos ?? []).filter((m) => (verAnulados || !m.anulada) && (!anio || m.fecha.startsWith(anio))
    && (!buscar || `${m.motivo ?? ""} ${m.proveedorOrigen ?? ""} ${m.medio ?? ""}`.toLowerCase().includes(buscar.toLowerCase())));
  // Orden por fecha sobre todos los movimientos (no solo la página); por defecto, más recientes primero.
  const ordenados = orden?.direction === "asc" ? filtrados : [...filtrados].reverse();
  const TAM = 50;
  const pagina = ordenados.slice((page - 1) * TAM, page * TAM);

  return (
    <div className="space-y-3">
      {isLoading && <LoadingState />}
      {isError && <ErrorState message="Ocurrió un error al obtener la cuenta del socio." onRetry={() => refetch()} />}

      {data && (
        <>
          <ControlBancoSocio idSocio={idSocio} />
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1 text-xs text-ink-secondary">
              <h2 className="text-lg font-semibold text-ink-primary">{data.nombre}</h2>
              <p>Saldo positivo: el socio le debe a la empresa. Negativo: a favor del socio.</p>
              {data.actualizada && (
                <p className="font-data">
                  Deuda actualizada = {formatCantidad(data.actualizada.kgCarne)} kg × novillo {formatMoneda(data.actualizada.novillo)}
                  {data.actualizada.fechaNovillo ? ` (${formatFecha(data.actualizada.fechaNovillo)})` : ""} + {formatMoneda(data.actualizada.dolares, "Dolares")} × BNA billete {formatMoneda(data.actualizada.dolar)}
                  {data.actualizada.fechaDolar ? ` (${formatFecha(data.actualizada.fechaDolar)})` : ""}
                  {data.actualizada.mutuoUSD !== 0 && ` · Mutuo aparte: ${formatMoneda(data.actualizada.mutuoUSD, "Dolares")} (hoy ${formatMoneda(data.actualizada.mutuoPesos)})`}
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-end gap-6 text-right">
              {[
                ...(data.actualizada ? [{ l: "Deuda actualizada", v: formatMoneda(data.actualizada.deudaActualizada) }] : []),
                ...(data.actualizada && data.actualizada.mutuoUSD !== 0 ? [{ l: "Mutuo US$", v: formatMoneda(data.actualizada.mutuoUSD, "Dolares") }] : []),
                { l: "Saldo $", v: formatMoneda(data.saldo) },
                { l: "Saldo US$", v: formatMoneda(data.saldoUSD, "Dolares") },
                { l: "Saldo kg carne", v: `${formatCantidad(data.saldoKgCarne)} kg` },
              ].map((k, i) => (
                <div key={k.l}>
                  <div className="text-xs uppercase text-ink-muted">{k.l}</div>
                  <div className={`font-data font-semibold text-ink-primary ${i === 0 ? "text-xl" : "text-base"}`}>{k.v}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <SoloLectura>
              <button type="button" onClick={() => setDrawer("pago")} className="rounded-md bg-finance px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-finance/90">Pagó un gasto de Giamigli…</button>
              <button type="button" onClick={() => setDrawer("asiento")} className="rounded-md border border-border px-3 py-2 text-sm hover:bg-surface-sunken">+ Nuevo asiento</button>
              <button type="button" onClick={() => setDrawer("efectivo")} className="rounded-md border border-border px-3 py-2 text-sm hover:bg-surface-sunken">Aporte / retiro en efectivo…</button>
            </SoloLectura>
            <AsignarGastoForm idSocio={idSocio} onAsignado={recargar} />
            <SoloLectura>
              <button type="button" onClick={() => setMostrarDevolucion((v) => !v)} className="rounded-md border border-border px-3 py-2 text-sm hover:bg-surface-sunken">
                {mostrarDevolucion ? "Cancelar devolución" : "Registrar devolución…"}
              </button>
            </SoloLectura>
          </div>

          {mostrarDevolucion && (
            <div className="space-y-2 rounded-md border border-border bg-surface-sunken p-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <label className="text-sm">
                  Importe
                  <MoneyInput className={filterInputClass} moneda="Pesos" value={importe} onChange={setImporte} />
                </label>
                <label className="text-sm">
                  Fecha
                  <input
                    type="date"
                    className={filterInputClass}
                    value={fecha}
                    onChange={(e) => setFecha(e.target.value)}
                  />
                </label>
                <label className="text-sm">
                  Medio
                  <select className={filterInputClass} value={medio} onChange={(e) => setMedio(e.target.value)}>
                    {MEDIOS_DEVOLUCION.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-sm sm:col-span-1">
                  Motivo
                  <input
                    className={filterInputClass}
                    value={motivo}
                    onChange={(e) => setMotivo(e.target.value)}
                    placeholder="Ej: pago en efectivo"
                  />
                </label>
              </div>
              {error && <p className="text-sm text-status-danger">{error}</p>}
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  disabled={guardando}
                  onClick={confirmarDevolucion}
                  className="rounded-md bg-finance font-medium text-white shadow-sm transition-colors hover:bg-finance/90 disabled:opacity-60 px-3 py-1.5 text-sm"
                >
                  {guardando ? "Guardando…" : "Confirmar"}
                </button>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-end gap-2 text-xs text-ink-secondary">
            <label className="flex flex-col gap-0.5">Buscar<input className={`${filterInputClass} w-64`} value={buscar} onChange={(e) => { setBuscar(e.target.value); setPage(1); }} placeholder="Concepto, proveedor…" /></label>
            <label className="flex flex-col gap-0.5">Año<select className={`${filterInputClass} w-28`} value={anio} onChange={(e) => { setAnio(e.target.value); setPage(1); }}>
              <option value="">Todos</option>
              {Array.from(new Set(data.movimientos.map((m) => m.fecha.slice(0, 4)))).sort().reverse().map((a) => <option key={a}>{a}</option>)}
            </select></label>
            <label className="flex h-8 items-center gap-1"><input type="checkbox" checked={verAnulados} onChange={(e) => { setVerAnulados(e.target.checked); setPage(1); }} /> Anulados</label>
          </div>
          <SideDrawer open={drawer !== null} onClose={() => setDrawer(null)} maxWidthClass={drawer === "efectivo" || drawer === "pago" ? "max-w-3xl" : "max-w-lg"}
            title={drawer === "pago" ? `Gasto de Giamigli pagado por ${data.nombre}` : drawer === "efectivo" ? `Aporte o retiro en efectivo — ${data.nombre}` : typeof drawer === "object" && drawer ? "Editar asiento" : `Nuevo asiento — ${data.nombre}`}>
            {drawer === "pago" ? <PagoProveedorSocioForm idSocio={idSocio} onListo={() => { setDrawer(null); recargar(); }} />
              : drawer === "efectivo" ? <EfectivoSocioForm idSocio={idSocio} onListo={() => { setDrawer(null); recargar(); }} />
              : drawer !== null && <AsientoSocioForm key={typeof drawer === "object" ? drawer.idMovimiento : "nuevo"} idSocio={idSocio} movimiento={typeof drawer === "object" ? drawer : undefined} onListo={() => setDrawer(null)} />}
          </SideDrawer>
          <DataTable
            columns={columns}
            rows={pagina}
            keyField={(m) => m.idMovimiento}
            layout="fixed"
            stickyHeader
            rowClassName={(m) => (m.anulada ? "line-through text-ink-muted" : undefined)}
            rowActions={acciones}
            emptyMessage="Sin movimientos registrados para este socio."
            page={page}
            pageSize={TAM}
            total={ordenados.length}
            onPageChange={setPage}
            sort={orden}
            onSortChange={(x) => { setOrden(x ?? { key: "fecha", direction: orden?.direction === "desc" ? "asc" : "desc" }); setPage(1); }}
          />
        </>
      )}

      <Link href="/finanzas/cuentas-socios" className="text-sm text-finance underline">
        Volver al listado de socios
      </Link>
    </div>
  );
}
