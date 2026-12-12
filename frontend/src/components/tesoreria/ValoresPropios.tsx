"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { RangoFechas } from "@/components/ui/RangoFechas";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { TiraIndicadores } from "@/components/ui/TiraIndicadores";
import { ContactoLink } from "@/components/ui/ContactoLink";
import { LoadingState, ErrorState } from "@/components/ui/States";
import { MovimientosPorMedio } from "@/components/tesoreria/MovimientosPorMedio";
import { formatCantidad, formatFecha, formatMoneda } from "@/lib/format";
import { fetchChequesEntregados, type ChequeEntregado } from "@/services/tesoreriaApi";

const TONO: Record<ChequeEntregado["estado"], "success" | "warning" | "danger" | "neutral"> = {
  Debitado: "success", "A debitar": "warning", Demorado: "danger", "Sin débito identificado": "neutral", Endosado: "neutral", Anulado: "neutral",
};

/** 056: cheques entregados desde 2021 (eCheqs, endosos y papel), leídos solos de la carpeta de cheques electrónicos.
 * Lo anterior queda como historial de consulta. */
export function ValoresPropios() {
  const [rango, setRango] = useState({ desde: "", hasta: "" });
  const [pendientes, setPendientes] = useState(false);
  const [page, setPage] = useState(1);
  const [historial, setHistorial] = useState(false);
  const q = useQuery({
    queryKey: ["cheques-entregados", rango, pendientes],
    queryFn: () => fetchChequesEntregados({ fechaDesde: rango.desde || undefined, fechaHasta: rango.hasta || undefined, pendientes }),
  });
  const pageSize = 50;
  const filas = q.data?.items ?? [];
  const columnas: DataTableColumn<ChequeEntregado>[] = [
    { key: "fechaPago", header: "Fecha de pago", numeric: true, render: (c) => (c.fechaPago ? formatFecha(c.fechaPago) : "—") },
    { key: "numero", header: "Número", numeric: true, render: (c) => (c.numero ? c.numero.replace(/^0+/, "") : "—") },
    { key: "tipo", header: "Tipo", render: (c) => c.tipo },
    { key: "proveedor", header: "Proveedor", render: (c) => <ContactoLink idContacto={c.idContacto} razonSocial={c.proveedor} /> },
    { key: "detalle", header: "Detalle", wrap: true, render: (c) => c.detalle ?? "" },
    { key: "fechaEntrega", header: "Entregado", numeric: true, render: (c) => (c.fechaEntrega ? `${formatFecha(c.fechaEntrega)}${c.fechaEstimada ? " (aprox.)" : ""}` : "—") },
    { key: "importe", header: "Importe", numeric: true, align: "right",
      render: (c) => <>{formatMoneda(c.importe)}{c.importeUsd != null && <span className="block text-xs text-ink-secondary">{formatMoneda(c.importeUsd, "Dolares")}</span>}</> },
    { key: "estado", header: "Estado",
      render: (c) => <span className="inline-flex items-center gap-1"><StatusBadge label={c.estado} tone={TONO[c.estado]} />{c.fechaDebito && <span className="text-xs text-ink-secondary">{formatFecha(c.fechaDebito)}</span>}</span> },
  ];
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {q.data && (
          <TiraIndicadores compacta items={[
            { titulo: "A debitar", valor: formatMoneda(q.data.aDebitar), pie: `${formatCantidad(q.data.cantidadADebitar)} cheques · clic para ${pendientes ? "ver todos" : "ver solo pendientes"}`,
              aviso: q.data.cantidadADebitar > 0, activo: pendientes, onClick: () => { setPage(1); setPendientes(!pendientes); } },
          ]} />
        )}
        <RangoFechas etiqueta="" valor={rango} onChange={(r) => { setPage(1); setRango(r); }} />
      </div>
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState message="No se pudieron leer los cheques." onRetry={() => q.refetch()} />}
      {q.data && (
        <DataTable columns={columnas} rows={filas.slice((page - 1) * pageSize, page * pageSize)} keyField={(c) => `${c.numero}-${c.fechaPago}-${c.importe}-${c.tipo}`}
          emptyMessage="No hay cheques en este rango." page={page} pageSize={pageSize} total={filas.length} onPageChange={setPage} />
      )}
      <button type="button" className="text-sm underline" onClick={() => setHistorial(!historial)}>
        {historial ? "Ocultar" : "Ver"} historial hasta abril de 2021
      </button>
      {historial && <MovimientosPorMedio medio="valores-propios" />}
    </div>
  );
}
