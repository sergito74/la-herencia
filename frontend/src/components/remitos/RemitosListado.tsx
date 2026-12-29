"use client";

import { formatFecha } from "@/lib/format";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { fetchRemitos, urlExportarRemitos, type FiltrosRemitos, type RemitoListItem } from "@/services/remitosApi";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { FilterSubmitButton, filterInputClass } from "@/components/ui/FilterBar";
import { RangoFechas } from "@/components/ui/RangoFechas";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { BadgeFactura, BadgeRenglones, BotonExcel } from "@/components/remitos/EstadosRemito";

const ESTADOS = [
  { value: "", label: "Todos" },
  { value: "sinFactura", label: "Sin factura" },
  { value: "sinVincular", label: "Renglones sin vincular" },
  { value: "parcial", label: "Vinculación parcial" },
  { value: "completo", label: "Vinculación completa" },
  { value: "conDiferencia", label: "Con diferencia" },
  { value: "revisar", label: "Duplicados a revisar" },
  { value: "anulado", label: "Anulados" },
];

interface Form {
  idProveedor: number | null;
  proveedor: string | null;
  producto: string;
  nroRemito: string;
  fechaDesde: string;
  fechaHasta: string;
  estado: string;
}

const VACIO: Form = { idProveedor: null, proveedor: null, producto: "", nroRemito: "", fechaDesde: "", fechaHasta: "", estado: "" };

const COLUMNAS: DataTableColumn<RemitoListItem>[] = [
  {
    key: "fecha",
    header: "Fecha",
    numeric: true,
    render: (r) => (
      <Link className="whitespace-nowrap text-finance underline" href={`/produccion/remitos/${r.idRemito}`}>
        {formatFecha(r.fecha)}
      </Link>
    ),
  },
  { key: "proveedor", header: "Proveedor", render: (r) => r.proveedor ?? "—" },
  {
    key: "nro",
    header: "N° de remito",
    render: (r) => (
      <span className="whitespace-nowrap">
        {r.nroRemito ?? "—"}
        {r.revisarDuplicado && (
          <span className="ml-1">
            <StatusBadge label="Duplicado" tone="warning" />
          </span>
        )}
        {r.anulado && (
          <span className="ml-1">
            <StatusBadge label="Anulado" tone="danger" />
          </span>
        )}
      </span>
    ),
  },
  { key: "productos", header: "Productos", render: (r) => <span className="block max-w-[26rem] truncate text-xs" title={r.productos || undefined}>{r.productos || "—"}</span> },
  {
    key: "factura",
    header: "Factura",
    render: (r) => (
      <div className="space-y-0.5">
        <BadgeFactura estado={r.estadoFactura} dias={r.diasSinFactura} />
        {r.facturas.length > 0 && <div className="text-xs text-ink-secondary">{r.facturas.join(", ")}</div>}
      </div>
    ),
  },
  { key: "renglones", header: "Renglones", render: (r) => <BadgeRenglones estado={r.estadoRenglones} /> },
];

/** Listado de remitos (010): por proveedor y fecha, con filtros por producto y estado. */
export function RemitosListado() {
  const [form, setForm] = useState<Form>(VACIO);
  const [aplicados, setAplicados] = useState<Form>(VACIO);
  const [page, setPage] = useState(1);

  const filtros: FiltrosRemitos = {
    idProveedor: aplicados.idProveedor,
    producto: aplicados.producto || undefined,
    nroRemito: aplicados.nroRemito || undefined,
    fechaDesde: aplicados.fechaDesde || undefined,
    fechaHasta: aplicados.fechaHasta || undefined,
    estado: aplicados.estado || undefined,
  };
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["remitos", filtros, page],
    queryFn: () => fetchRemitos(filtros, page),
    staleTime: 0,
  });

  function aplicar(nuevo: Form) {
    setForm(nuevo);
    setAplicados(nuevo);
    setPage(1);
  }

  return (
    <div className="space-y-2">
      {/* 29/12/2026 (plantilla): estado, filtros y acciones en una sola fila. */}
      <form className="flex min-h-[2.125rem] flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); aplicar(form); }}>
        <select className={`${filterInputClass} w-48`} aria-label="Estado" value={aplicados.estado}
          onChange={(e) => aplicar({ ...form, estado: e.target.value as Form["estado"] })}>
          {ESTADOS.map((e) => <option key={e.value} value={e.value}>{e.label}</option>)}
        </select>
        <div className="w-52">
          <ContactoSelect value={form.idProveedor} razonSocial={form.proveedor} tipoContacto={["Proveedor", "Multiple"]} ariaLabel="Proveedor"
            onChange={(id, nombre) => setForm({ ...form, idProveedor: id, proveedor: nombre })} placeholder="Proveedor…" />
        </div>
        <input className={`${filterInputClass} w-48`} aria-label="Producto" value={form.producto} onChange={(e) => setForm({ ...form, producto: e.target.value })} placeholder="Producto o principio activo…" />
        <input className={`${filterInputClass} w-32`} aria-label="Número de remito" value={form.nroRemito} onChange={(e) => setForm({ ...form, nroRemito: e.target.value })} placeholder="N° de remito" />
        <RangoFechas etiqueta="" valor={{ desde: form.fechaDesde, hasta: form.fechaHasta }}
          onChange={(r) => aplicar({ ...form, fechaDesde: r.desde, fechaHasta: r.hasta })} />
        <FilterSubmitButton />
        <div className="ml-auto flex items-center gap-2">
          <BotonExcel href={urlExportarRemitos(filtros)} />
          <Link href="/produccion/remitos/nuevo" className="inline-flex h-8 items-center justify-center gap-1.5 rounded-md bg-accion px-3 text-sm font-medium text-white hover:bg-accion-hover">
            + Nuevo remito
          </Link>
        </div>
      </form>

      {isLoading && <LoadingState />}
      {isError && <ErrorState message="No se pudieron cargar los remitos." onRetry={() => refetch()} />}
      {data && (
        <DataTable
          columns={COLUMNAS}
          rows={data.items}
          keyField={(r) => r.idRemito}
          emptyMessage="No hay remitos con estos filtros."
          page={data.page}
          pageSize={data.pageSize}
          total={data.total}
          onPageChange={setPage}
        />
      )}
    </div>
  );
}
