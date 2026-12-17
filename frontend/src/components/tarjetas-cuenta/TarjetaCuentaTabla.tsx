"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { EncabezadoCuenta } from "@/components/cajas-efectivo/EncabezadoCuenta";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { Saldo } from "@/components/ui/Saldo";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda } from "@/lib/format";
import {
  fetchCuentaTarjeta,
  urlExportarCuentaTarjeta,
  type AgruparCuenta,
  type EstadoVinculo,
  type FilaCuenta,
} from "@/services/tarjetasCuentaApi";

const VINCULO: Record<EstadoVinculo, string> = {
  vinculado: "Con proveedor",
  "resto-con-proveedor": "Resto del proveedor",
  "sin-proveedor": "Sin proveedor",
  "cruzado-con-devolucion": "Cruzado con devolución",
};

function destino(f: FilaCuenta): string | null {
  const r = f.referencia;
  if (!r) return null;
  if (r.tipo === "movimiento-bancario" && r.medio && r.idMovimiento) {
    return `/finanzas/tesoreria?medio=${r.medio}&highlight=${r.idMovimiento}`;
  }
  if (r.tipo === "cruce") return "/finanzas/tarjetas/control";
  if (r.idResumen) return `/finanzas/tarjetas/resumenes/${r.idResumen}`;
  return null;
}

/** Cuenta de una tarjeta: movimientos cronológicos o por resumen, con filtros y exportación (034, FR-010/FR-011). */
export function TarjetaCuentaTabla({ idTarjeta }: { idTarjeta: number }) {
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");
  const [agrupar, setAgrupar] = useState<AgruparCuenta>("movimientos");
  const [orden, setOrden] = useState<"asc" | "desc">("desc");
  const filtros = { desde: desde || undefined, hasta: hasta || undefined, agrupar };
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["tarjeta-cuenta", idTarjeta, desde, hasta, agrupar],
    queryFn: () => fetchCuentaTarjeta(idTarjeta, filtros),
    refetchOnMount: "always",
  });

  if (isLoading) return <LoadingState />;
  if (isError || !data) return <ErrorState message="Ocurrió un error al cargar la cuenta de la tarjeta." onRetry={() => refetch()} />;

  // 17/12/2026: mismo formato que Cajas y Tesorería: Debe = lo que sale (consumos del resumen), Haber = lo que entra (pagos),
  // una línea por fila, todos los movimientos ordenados por fecha (más recientes primero) y negativos en rojo.
  const filas = data.filas.map((f, i) => ({ ...f, _i: i }));
  const ordenadas = orden === "desc" ? [...filas].reverse() : filas;
  const vacio = "";
  const columnas: DataTableColumn<FilaCuenta & { _i: number }>[] = [
    { key: "fecha", header: "Fecha", sortValue: (f) => f.fecha, width: "w-[6.5rem]", render: (f) => formatFecha(f.fecha) },
    { key: "origen", header: "Tipo", width: "w-[10rem]", render: (f) => <span className="block truncate" title={f.origen}>{f.origen}</span> },
    { key: "codigo", header: "Resumen", width: "w-[7rem]", render: (f) => { const href = destino(f); return href && (f.codigo ?? f.idResumen) ? <Link className="text-finance hover:underline" href={href}>{f.codigo ?? f.idResumen}</Link> : (f.codigo ?? ""); } },
    { key: "detalle", header: "Detalle", render: (f) => { const href = destino(f); const t = <span className="block truncate" title={f.detalle ?? ""}>{f.detalle}</span>; return href && !f.codigo ? <Link className="text-finance hover:underline" href={href}>{t}</Link> : t; } },
    { key: "proveedor", header: "Proveedor", render: (f) => <span className="block truncate" title={f.proveedor ?? ""}>{f.proveedor}</span> },
    { key: "debe", header: "Debe", numeric: true, align: "right", width: "w-[8.5rem]", render: (f) => (f.deuda ? formatMoneda(f.deuda) : vacio) },
    { key: "haber", header: "Haber", numeric: true, align: "right", width: "w-[8.5rem]", render: (f) => (f.credito ? <span className="text-finance">{formatMoneda(f.credito)}</span> : vacio) },
    { key: "saldo", header: "Saldo", numeric: true, align: "right", width: "w-[9.5rem]", render: (f) => <Saldo className="font-semibold" valor={f.saldo} /> },
    { key: "vinculo", header: "Vínculo", width: "w-[9rem]", render: (f) => <span className="text-xs">{f.estadoVinculo ? VINCULO[f.estadoVinculo] : ""}</span> },
  ];

  return (
    <div>
      <EncabezadoCuenta
        titulo={`Cuenta de ${data.tarjeta}`}
        acento="caja"
        ayuda={data.avisoSaldo}
        pestanas={<><Link href="/finanzas/tarjetas" className="px-2.5 py-1.5 text-ink-secondary hover:text-ink-primary">← Tarjetas</Link><span className="-mb-px border-b-2 border-current px-2.5 py-1.5 font-semibold text-finance">{data.tarjeta}</span></>}
        saldos={[
          { etiqueta: "Saldo", valor: formatMoneda(data.saldoFinal), principal: true },
          { etiqueta: "Exigible", valor: formatMoneda(data.detalleSaldo.exigible), nota: "Resúmenes ya cerrados" },
          { etiqueta: "Sin resumen", valor: formatMoneda(data.detalleSaldo.noResumido), nota: "Consumos todavía sin resumen" },
          { etiqueta: "Saldo inicial", valor: formatMoneda(data.saldoInicial) },
        ]}
        extras={<a className="text-sm text-finance hover:underline" href={urlExportarCuentaTarjeta(idTarjeta, filtros)}>Exportar a Excel</a>}
        aviso={data.apertura.contactoAnterior ? (
          <p className="rounded border border-border px-3 py-1.5 text-xs text-ink-secondary">
            Administración anterior ({data.apertura.contactoAnterior}): los pagos de esa etapa figuran aparte como apertura informativa y no forman parte de este saldo.
          </p>
        ) : undefined}
        filtros={<>
          <label className="flex items-center gap-1 text-xs">Desde <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} className="rounded border border-border px-2 py-0.5" /></label>
          <label className="flex items-center gap-1 text-xs">Hasta <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} className="rounded border border-border px-2 py-0.5" /></label>
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={agrupar === "resumenes"} onChange={(e) => setAgrupar(e.target.checked ? "resumenes" : "movimientos")} /> Ver por resumen</label>
        </>}
      />
      <DataTable
        columns={columnas}
        rows={ordenadas}
        keyField={(f) => `${f.origen}-${f._i}`}
        emptyMessage="No hay movimientos en el período."
        acento="caja"
        layout="fixed"
        stickyHeader
        sort={{ key: "fecha", direction: orden }}
        onSortChange={() => setOrden((o) => (o === "desc" ? "asc" : "desc"))}
        page={1}
        pageSize={ordenadas.length || 1}
        total={ordenadas.length}
        onPageChange={() => {}}
      />
      {data.cuotasAVencer.length > 0 && (
        <section className="mt-3">
          <h3 className="text-xs font-semibold text-ink-primary">Cuotas a vencer (informativo)</h3>
          <ul className="text-xs">
            {data.cuotasAVencer.map((c, i) => (
              <li key={i}>{formatFecha(c.fechaVencimiento)} — {formatMoneda(c.importe)}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
