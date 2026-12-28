"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Fragment, useState } from "react";

import { formatCantidad } from "@/lib/format";
import { anularRecuento, fetchRecuentoDetalle, fetchRecuentos, guardarRecuentoEnStocks, urlPdfRecuento } from "@/services/remitosApi";
import { ApiError } from "@/services/apiClient";
import { filterInputClass } from "@/components/ui/FilterBar";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { useToast } from "@/components/ui/Toast";

const aFecha = (v: string) => String(v).slice(0, 10).split("-").reverse().join("/");

const Cant = ({ v, signo = false }: { v: number; signo?: boolean }) => (
  <span className={v < 0 ? "text-status-danger" : undefined}>{signo && v > 0 ? "+" : ""}{formatCantidad(v)}</span>
);

/** Producto por producto: sistema, contado, diferencia y cómo se repartió en las órdenes de trabajo. */
function DetalleRecuento({ idRecuento }: { idRecuento: number }) {
  const q = useQuery({ queryKey: ["recuentos", "detalle", idRecuento], queryFn: () => fetchRecuentoDetalle(idRecuento) });
  const [todos, setTodos] = useState(false);
  if (q.isPending) return <p className="p-2 text-xs text-ink-secondary">Cargando…</p>;
  if (q.isError) return <p className="p-2 text-xs text-status-danger">No se pudo traer el detalle.</p>;
  const conDif = q.data.filter((r) => r.diferencia !== 0 || r.reasignacion);
  const filas = todos ? q.data : conDif;
  return (
    <div className="space-y-2 p-2">
      <div className="flex items-center gap-3 text-xs">
        <span>{conDif.length} con diferencia · {q.data.length - conDif.length} coinciden con el sistema</span>
        <button type="button" className="underline text-ink-secondary" onClick={() => setTodos(!todos)}>
          {todos ? "Ver solo los que tienen diferencia" : "Ver todos los productos"}
        </button>
      </div>
      {filas.length === 0 ? (
        <p className="text-xs text-ink-secondary">Todos los productos coincidieron con el sistema.</p>
      ) : (
        <table className="min-w-full divide-y divide-border text-xs">
          <thead className="text-left text-ink-secondary">
            <tr>
              <th className="px-1.5 py-1 font-medium">Producto</th>
              <th className="px-1.5 py-1 text-right font-medium">Sistema</th>
              <th className="px-1.5 py-1 text-right font-medium">Contado</th>
              <th className="px-1.5 py-1 text-right font-medium">Diferencia</th>
              <th className="px-1.5 py-1 font-medium">Repartido en órdenes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {filas.map((r) => (
              <tr key={r.idProducto} className="align-top">
                <td className="px-1.5 py-1">
                  {r.producto}
                  {r.tipo && <span className="block text-ink-secondary">{r.tipo}</span>}
                </td>
                <td className="px-1.5 py-1 text-right font-data">{formatCantidad(r.sistema)}</td>
                <td className="px-1.5 py-1 text-right font-data">{formatCantidad(r.contado)}</td>
                <td className="px-1.5 py-1 text-right font-data">{r.diferencia === 0 ? "—" : <Cant v={r.diferencia} signo />}</td>
                <td className="px-1.5 py-1">
                  {r.ordenes.length > 0 ? (
                    <ul className="space-y-0.5">
                      {r.ordenes.map((o) => (
                        <li key={o.idOrdenTrabajo} className="flex justify-between gap-3">
                          <Link className="underline" href={`/produccion/ordenes/${o.idOrdenTrabajo}`}>
                            Orden {o.idOrdenTrabajo} · {aFecha(o.fecha)}
                          </Link>
                          {/* Ajuste al consumo de la orden: faltante suma consumo, sobrante lo resta. */}
                          <span className="font-data">{o.cantidad > 0 ? "+" : ""}{formatCantidad(o.cantidad)} de consumo</span>
                        </li>
                      ))}
                    </ul>
                  ) : r.sinImputar ? (
                    <span className="text-ink-secondary">Sin órdenes en el período: quedó como faltante o sobrante sin imputar</span>
                  ) : r.diferencia !== 0 ? (
                    <span className="text-ink-secondary">—</span>
                  ) : null}
                  {r.reasignacion && (
                    <div className="mt-1.5 rounded border border-border bg-surface-sunken/40 p-1.5">
                      <p className="mb-0.5 text-ink-secondary">
                        Lo que quedaba en el depósito no alcanzaba para lo asignado a cultivos sin sembrar:{" "}
                        <Link className="underline" href={`/produccion/ordenes/${r.reasignacion.idOrdenTrabajo}`}>
                          orden {r.reasignacion.idOrdenTrabajo}
                        </Link>
                      </p>
                      <ul className="space-y-0.5">
                        {r.reasignacion.cultivos.map((c) => (
                          <li key={c.cultivo} className="flex justify-between gap-3">
                            <span>{c.cultivo}</span>
                            <span className="font-data">
                              {formatCantidad(c.antes)} → {formatCantidad(c.despues)} (<Cant v={c.despues - c.antes} signo />)
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {r.observaciones && <p className="mt-1 text-ink-secondary">{r.observaciones}</p>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/** Recuentos físicos grabados. Anular uno deshace sus ajustes en las órdenes y sus faltantes/sobrantes sin imputar. */
export function RecuentosListado({ onAnulado }: { onAnulado: () => void }) {
  const { showToast } = useToast();
  const { data, refetch } = useQuery({ queryKey: ["recuentos"], queryFn: fetchRecuentos, staleTime: 0 });
  const [anulando, setAnulando] = useState<number | null>(null);
  const [motivo, setMotivo] = useState("");
  const [abierto, setAbierto] = useState<number | null>(null);

  async function anular(id: number) {
    try {
      await anularRecuento(id, motivo);
      showToast("Recuento anulado: se deshicieron sus ajustes.", "success");
      setAnulando(null);
      setMotivo("");
      refetch();
      onAnulado();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "No se pudo anular el recuento.", "danger");
    }
  }

  async function guardarEnStocks(id: number, reemplazar = false) {
    try {
      const r = await guardarRecuentoEnStocks(id, reemplazar);
      showToast(`Guardado «${r.archivo}» en ${r.carpeta}.`, "success");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && !reemplazar) {
        if (window.confirm(`${e.message}\n¿Querés reemplazarlo?`)) await guardarEnStocks(id, true);
        return;
      }
      showToast(e instanceof ApiError ? e.message : "No se pudo guardar el recuento.", "danger");
    }
  }

  if (!data) return null;
  if (!data.length) return <p className="text-sm text-ink-secondary">Todavía no hay recuentos grabados.</p>;
  return (
    <div className="space-y-2">
      <h2 className="text-sm font-medium">Recuentos físicos</h2>
      <div className="overflow-auto max-h-[calc(100vh-7rem)] rounded-md border border-border">
        <table className="min-w-full divide-y divide-border text-xs">
          <thead className="sticky top-0 z-10 bg-surface-sunken text-left">
            <tr>
              {["Fecha", "Motivo", "Productos contados", "Con diferencia", "Ajustes en órdenes", "Sin imputar", ""].map((h) => (
                <th key={h} className="whitespace-nowrap px-1.5 py-1 font-medium text-ink-secondary">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data.map((r) => (
              <Fragment key={r.idRecuento}>
              <tr>
                <td className="px-1.5 py-1 font-data">{aFecha(r.fecha)}</td>
                <td className="px-1.5 py-1">
                  {r.motivo}
                  {r.anulado && (
                    <span className="ml-1" title={r.motivoAnulacion ?? undefined}>
                      <StatusBadge label="Anulado" tone="danger" />
                    </span>
                  )}
                </td>
                <td className="px-1.5 py-1 text-right font-data">{r.productos}</td>
                <td className="px-1.5 py-1 text-right font-data">{r.conDiferencia}</td>
                <td className="px-1.5 py-1 text-right font-data">{r.ajustesOrden}</td>
                <td className="px-1.5 py-1 text-right font-data">{r.sinImputar}</td>
                <td className="whitespace-nowrap px-1.5 py-1">
                  <button type="button" className="mr-3 text-xs underline" onClick={() => setAbierto(abierto === r.idRecuento ? null : r.idRecuento)}>
                    {abierto === r.idRecuento ? "Cerrar detalle" : "Ver detalle"}
                  </button>
                  {!r.anulado && (
                    <>
                      <a className="mr-3 text-xs underline" href={urlPdfRecuento(r.idRecuento)} target="_blank" rel="noreferrer">
                        PDF
                      </a>
                      <button type="button" className="mr-3 text-xs underline" onClick={() => guardarEnStocks(r.idRecuento)}>
                        Guardar en Stocks
                      </button>
                    </>
                  )}
                  {r.anulado ? null : anulando === r.idRecuento ? (
                    <span className="flex items-center gap-1">
                      <input className={`${filterInputClass} w-36 px-1 py-0.5 text-xs`} placeholder="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
                      <button type="button" disabled={!motivo.trim()} className="text-xs text-status-danger underline disabled:opacity-40" onClick={() => anular(r.idRecuento)}>
                        OK
                      </button>
                      <button type="button" className="text-xs text-ink-secondary" onClick={() => setAnulando(null)}>
                        ✕
                      </button>
                    </span>
                  ) : (
                    <button type="button" className="text-xs text-ink-secondary underline hover:text-status-danger" onClick={() => setAnulando(r.idRecuento)}>
                      Anular
                    </button>
                  )}
                </td>
              </tr>
              {abierto === r.idRecuento && (
                <tr>
                  <td colSpan={7} className="bg-surface-sunken/40">
                    <DetalleRecuento idRecuento={r.idRecuento} />
                  </td>
                </tr>
              )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
