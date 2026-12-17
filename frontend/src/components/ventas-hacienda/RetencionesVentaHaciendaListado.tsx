"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import {
  fetchRetencionesVentaHacienda,
  type RetencionVentaHacienda,
} from "@/services/ventasHaciendaApi";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { CargaCertificadoRetencion } from "./CargaCertificadoRetencion";
import { ContactoLink } from "@/components/ui/ContactoLink";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { FilterBar, FilterSubmitButton } from "@/components/ui/FilterBar";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatMoneda, formatFecha } from "@/lib/format";

const COLUMNS: DataTableColumn<RetencionVentaHacienda>[] = [
  { key: "fecha", header: "Fecha", numeric: true, sortValue: (r) => r.fecha, render: (r) => formatFecha(r.fecha) },
  {
    key: "contacto",
    header: "Contacto",
    sortValue: (r) => r.contacto,
    render: (r) => <ContactoLink idContacto={r.idContacto} razonSocial={r.contacto} />,
  },
  {
    key: "documento",
    header: "Documento",
    render: (r) => `${r.documento ?? "—"} ${r.numeroDocumento ?? ""}`.trim(),
  },
  {
    key: "importe",
    header: "Importe",
    align: "right",
    numeric: true,
    sortValue: (r) => r.importe,
    render: (r) => (r.importe != null ? formatMoneda(r.importe) : "—"),
  },
];

/**
 * Listado independiente de retenciones de venta de hacienda (005 US4:
 * FR-004). NO se anida bajo una venta: no existe una clave confiable
 * hacia una venta específica (confirmado contra datos reales, ver
 * research.md).
 */
export function RetencionesVentaHaciendaListado({ highlightKey }: { highlightKey?: number }) {
  const [contacto, setContacto] = useState<{ id: number | null; nombre: string | null }>({
    id: null,
    nombre: null,
  });
  const [appliedContacto, setAppliedContacto] = useState("");
  const [page, setPage] = useState(1);
  const [cargar, setCargar] = useState(false);
  const pageSize = 50;

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["ventas-hacienda-retenciones", appliedContacto, page],
    queryFn: () =>
      fetchRetencionesVentaHacienda({
        contacto: appliedContacto || undefined,
        page,
        pageSize,
      }),
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setAppliedContacto(contacto.nombre ?? "");
  }

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <SoloLectura>
          <button className="rounded-sm bg-agro px-4 py-2 text-sm text-white hover:opacity-90" onClick={() => setCargar(true)}>
            + Cargar certificado
          </button>
        </SoloLectura>
      </div>
      <SideDrawer open={cargar} onClose={() => setCargar(false)} title="Cargar certificado de retención" maxWidthClass="max-w-2xl">
        {cargar && <CargaCertificadoRetencion onListo={() => setCargar(false)} />}
      </SideDrawer>

      <FilterBar onSubmit={handleSubmit}>
        <ContactoSelect
          label="Contacto"
          value={contacto.id}
          razonSocial={contacto.nombre}
          onChange={(id, nombre) => setContacto({ id, nombre })}
          placeholder="Buscar contacto…"
        />
        <FilterSubmitButton />
      </FilterBar>

      {isLoading && <LoadingState />}
      {isError && (
        <ErrorState message="Ocurrió un error al buscar retenciones." onRetry={() => refetch()} />
      )}

      {data && (
        <DataTable
          columns={COLUMNS}
          rows={data.items}
          keyField={(r) => r.idRetencion}
          emptyMessage="Sin resultados para esta búsqueda."
          page={data.page}
          pageSize={data.pageSize}
          total={data.total}
          onPageChange={setPage}
          highlightKey={highlightKey}
        />
      )}
    </div>
  );
}
