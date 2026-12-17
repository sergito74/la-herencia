"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { Tabs } from "@/components/ui/Tabs";

import {
  fetchMovimientosCaja,
  fetchSaldoCaja,
  transferenciasPendientesCaja,
  type CajaSlug,
  type MovimientoCajaEfectivo,
} from "@/services/cajasEfectivoApi";
import { DataTable, type DataTableColumn, type SortState } from "@/components/ui/DataTable";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda } from "@/lib/format";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { fetchSocios } from "@/services/cuentasSociosApi";
import { listarArqueosCaja, monedaCaja, TIPOS_CAJA } from "@/services/cajasEfectivoApi";
import { OperacionCajaForm } from "./OperacionCajaForm";
import { ArqueoCajaPanel } from "./ArqueoCajaPanel";
import { ImportacionCajaPanel } from "./ImportacionCajaPanel";
import { DetalleOperacionCaja } from "./DetalleOperacionCaja";

const NOMBRES: Record<CajaSlug, string> = {
  "giamigli-dolares": "Caja de efectivo — Giamigli US$",
  "giamigli-sa": "Caja de efectivo — Giamigli SA",
  "campo-chica": "Caja chica del campo",
  "condominio-lsc": "Movimientos del Condominio con Giamigli",
};

/** 17/12/2026: todas las cajas muestran Debe (entra a la caja), Haber (sale) y Saldo; se ordenan por fecha
 * en el servidor (todos los movimientos, no solo la página), por defecto de más recientes a menos recientes. */
function columnasCaja(moneda: "Pesos" | "Dolares", esCondominio: boolean): DataTableColumn<MovimientoCajaEfectivo>[] {
  const monto = (v: number) => formatMoneda(v, moneda);
  return [
    { key: "fecha", header: "Fecha", width: "w-[6rem]", numeric: true, sortValue: (m) => m.fecha, render: (m) => formatFecha(m.fecha) },
    { key: "concepto", header: "Concepto", width: "w-[28%]", render: (m) => <span className="block truncate" title={m.concepto ?? ""}>{m.concepto ?? ""}</span> },
    { key: "detalle", header: "Detalle", render: (m) => { const t = [m.detalle, m.numeroDocumento].filter(Boolean).join(" · "); return <span className="block truncate" title={t}>{t}</span>; } },
    { key: "cuenta", header: "Cta.", width: "w-[3.5rem]", render: (m) => <span className="block text-center text-ink-secondary" title="Cuenta A/B">{m.cuenta ?? ""}</span> },
    { key: "debe", header: "Debe", align: "right", numeric: true, width: "w-[8rem]", render: (m) => <span className="text-ink-secondary">{m.importe > 0 ? monto(m.importe) : ""}</span> },
    { key: "haber", header: "Haber", align: "right", numeric: true, width: "w-[8rem]", render: (m) => <span className="text-ink-secondary">{m.importe < 0 ? monto(-m.importe) : ""}</span> },
    {
      key: "saldo", header: esCondominio ? "Neto" : "Saldo", align: "right", numeric: true, width: "w-[8.5rem]",
      render: (m) => (m.anulada || m.saldoCorridoDecimal == null ? "—" : <span className="font-medium text-ink-primary">{monto(Number(m.saldoCorridoDecimal))}</span>),
    },
  ];
}

/** Caja 038: operaciones, consulta, arqueos e importación con permisos existentes. */
export function CajaEfectivo({ caja }: { caja: CajaSlug }) {
  const esCondominio = caja === "condominio-lsc";
  const moneda = monedaCaja(caja);
  const columns = columnasCaja(moneda, esCondominio);
  const [page, setPage] = useState(1);
  const [orden, setOrden] = useState<SortState>({ key: "fecha", direction: "desc" });
  const params = useSearchParams();
  const [vista, setVista] = useState<"movimientos" | "arqueos" | "importar">("movimientos");
  const [nuevo, setNuevo] = useState(params.get("nuevo") === "1");
  useEffect(() => { if (params.get("nuevo") === "1") setNuevo(true); }, [params]);
  const [detalle, setDetalle] = useState<number | null>(null);
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");
  const [tipo, setTipo] = useState("");
  const [contacto, setContacto] = useState<number | null>(null);
  const [nombreContacto, setNombreContacto] = useState<string | null>(null);
  const [socio, setSocio] = useState(0);
  const [anulados, setAnulados] = useState(false);
  const [paginaPendientes, setPaginaPendientes] = useState(1);
  const pendientes = useQuery({ queryKey: ["caja-transferencias-pendientes", caja, paginaPendientes], queryFn: () => transferenciasPendientesCaja(caja, paginaPendientes), enabled: caja === "giamigli-sa" || caja === "campo-chica" });
  const pageSize = 50;
  const ultimo = useQuery({ queryKey: ["caja-arqueos", caja, 1], queryFn: () => listarArqueosCaja(caja), enabled: !esCondominio });
  const socios = useQuery({ queryKey: ["cuentas-socios"], queryFn: fetchSocios });

  const { data: saldo, isLoading: cargandoSaldo } = useQuery({
    queryKey: ["caja-efectivo-saldo", caja],
    queryFn: () => fetchSaldoCaja(caja),
  });

  const {
    data: movimientos,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["caja-efectivo-movimientos", caja, page, pageSize, desde, hasta, tipo, contacto, socio, anulados, orden?.direction],
    queryFn: () => fetchMovimientosCaja(caja, { page, pageSize, desde, hasta, tipo, idContacto: contacto ?? undefined, idSocio: socio || undefined, incluirAnuladas: anulados, orden: orden?.direction ?? "desc" }),
  });

  const hayFiltros = !!(desde || hasta || tipo || contacto || socio);
  const arqueo = ultimo.data?.items[0];
  const difArqueo = arqueo ? Number(arqueo.diferenciaVigenteDecimal) : 0;
  const input = "h-8 rounded-sm border border-border bg-surface px-2 text-sm";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="text-xs text-ink-secondary">
          {esCondominio
            ? "Solo movimientos vinculados con Giamigli. El neto no es el efectivo ni la deuda del Condominio (ver Cuenta con Giamigli)."
            : arqueo && <>Arqueo {formatFecha(arqueo.fechaCorte)} {difArqueo === 0 ? "✓" : <span className="text-status-danger">· diferencia {formatMoneda(difArqueo, moneda)}</span>}</>}
          {!esCondominio && ultimo.isError && <span role="alert"> No se pudo consultar el último arqueo. <button className="underline" onClick={() => ultimo.refetch()}>Reintentar</button></span>}
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <div className="text-xs uppercase text-ink-muted">{esCondominio ? "Neto" : "Saldo"}</div>
            <div className={`font-data text-xl font-semibold ${!esCondominio && saldo && saldo.saldo < 0 ? "text-status-danger" : "text-ink-primary"}`}>{cargandoSaldo ? "…" : formatMoneda(saldo?.saldo ?? 0, moneda)}</div>
          </div>
          <SoloLectura><button className="rounded-md bg-finance px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-finance/90 disabled:opacity-60" onClick={() => setNuevo(true)}>+ Nuevo movimiento</button></SoloLectura>
        </div>
      </div>
      <SideDrawer open={nuevo} onClose={() => setNuevo(false)} title={`Nuevo movimiento — ${NOMBRES[caja]}`} maxWidthClass="max-w-3xl">
        <SoloLectura><OperacionCajaForm key={caja} caja={caja} onSaved={id => { setNuevo(false); setDetalle(id); }} /></SoloLectura>
      </SideDrawer>
      <SideDrawer open={detalle !== null} onClose={() => setDetalle(null)} title="Detalle, auditoría y anulación" maxWidthClass="max-w-2xl">
        {detalle && <DetalleOperacionCaja key={detalle} id={detalle} onClose={() => setDetalle(null)} />}
      </SideDrawer>
      <Tabs idBase="caja" activa={vista} onChange={setVista} tabs={esCondominio ? [{ id: "movimientos", label: "Movimientos" }, { id: "importar", label: "Comparar con la planilla" }] : [{ id: "movimientos", label: "Movimientos" }, { id: "arqueos", label: "Arqueos" }, { id: "importar", label: "Comparar con la planilla" }]}>
      {!esCondominio && vista === "arqueos" && <ArqueoCajaPanel key={caja} caja={caja} onOperation={setDetalle} />}
      {vista === "importar" && <SoloLectura><ImportacionCajaPanel /></SoloLectura>}
      {vista === "movimientos" && <div className="space-y-2">
      {pendientes.isError && <p role="alert" className="text-sm">No se pudieron cargar las transferencias pendientes. <button className="underline" onClick={() => pendientes.refetch()}>Reintentar</button></p>}
      {!!pendientes.data?.total && <details className="rounded-md border border-status-warning/40 bg-status-warning/5 px-3 py-1.5 text-sm">
        <summary className="cursor-pointer">{pendientes.data.total === 1 ? "1 transferencia de socio sin conciliar" : `${pendientes.data.total} transferencias de socios sin conciliar`} · <span className="text-finance underline">Revisar</span></summary>
        <div className="mt-2 space-y-1">
          {pendientes.data.items.map(p => <div className="flex flex-wrap items-center justify-between gap-2" key={p.idOperacion}><span className="font-data">{formatFecha(p.fecha)} · {p.socio} · {formatMoneda(Number(p.importe))} · {p.banco === "bna" ? "Banco Nación" : p.banco === "galicia" ? "Galicia" : "Mercado Pago"}{p.numeroTransaccion && ` · N° ${p.numeroTransaccion}`}</span><button className="text-finance underline" onClick={() => setDetalle(p.idOperacion)}>Conciliar</button></div>)}
          {pendientes.data.total > pendientes.data.pageSize && <div className="flex gap-3 text-xs"><button disabled={paginaPendientes <= 1} onClick={() => setPaginaPendientes(p => p-1)}>Anterior</button><span>Página {paginaPendientes}</span><button disabled={paginaPendientes * pendientes.data.pageSize >= pendientes.data.total} onClick={() => setPaginaPendientes(p => p+1)}>Siguiente</button></div>}
        </div>
      </details>}
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div className="flex flex-wrap items-end gap-2 text-xs text-ink-secondary">
          <label className="flex flex-col gap-0.5">Desde<input className={`${input} w-36`} type="date" value={desde} onChange={e => { setDesde(e.target.value); setPage(1); }} /></label>
          <label className="flex flex-col gap-0.5">Hasta<input className={`${input} w-36`} type="date" value={hasta} onChange={e => { setHasta(e.target.value); setPage(1); }} /></label>
          <label className="flex flex-col gap-0.5">Tipo<select className={`${input} w-44`} value={tipo} onChange={e => { setTipo(e.target.value); setPage(1); }}><option value="">Todos</option>{Object.entries(TIPOS_CAJA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}<option value="diferencia_arqueo">Diferencia de arqueo</option></select></label>
          <div className="w-56"><ContactoSelect value={contacto} razonSocial={nombreContacto} label="Contacto" onChange={(id, nombre) => { setContacto(id); setNombreContacto(nombre); setPage(1); }} /></div>
          {!esCondominio && <label className="flex flex-col gap-0.5">Socio<select className={`${input} w-32`} value={socio} onChange={e => { setSocio(Number(e.target.value)); setPage(1); }}><option value={0}>Todos</option>{socios.data?.socios.map(s => <option key={s.idSocio} value={s.idSocio}>{s.nombre}</option>)}</select></label>}
          <label className="flex h-8 items-center gap-1"><input type="checkbox" checked={anulados} onChange={e => { setAnulados(e.target.checked); setPage(1); }} /> Anulados</label>
        </div>
        {movimientos && hayFiltros && <p className="font-data text-xs text-ink-secondary">Saldo anterior {formatMoneda(Number(movimientos.saldoAnteriorDecimal ?? 0), moneda)} · Movimientos filtrados {formatMoneda(Number(movimientos.subtotalFiltradoDecimal ?? 0), moneda)}</p>}
      </div>

      {isLoading && <LoadingState />}
      {isError && <ErrorState message="Ocurrió un error al obtener los movimientos." onRetry={() => refetch()} />}

      {movimientos && (
        <DataTable
          columns={columns}
          rows={movimientos.items}
          keyField={(m) => m.idMovimiento}
          layout="fixed"
          stickyHeader
          rowClassName={(m) => (m.anulada ? "line-through text-ink-muted" : undefined)}
          onRowClick={(m) => { if (m.idOperacion) setDetalle(m.idOperacion); }}
          rowActions={(m) => (m.idOperacion ? [{ label: "Ver, anular o corregir", onClick: () => setDetalle(m.idOperacion!) }] : [])}
          emptyMessage="Sin movimientos registrados para esta caja."
          page={movimientos.page}
          pageSize={movimientos.pageSize}
          total={movimientos.total}
          onPageChange={setPage}
          sort={orden}
          onSortChange={(s) => { setOrden(s ?? { key: "fecha", direction: orden?.direction === "desc" ? "asc" : "desc" }); setPage(1); }}
        />
      )}
      </div>}
      </Tabs>
    </div>
  );
}
