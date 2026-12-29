"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Fragment, useState } from "react";

import { formatCantidad, formatFecha } from "@/lib/format";
import { fetchAcopio, fetchDetalleAcopio, type OpcionesImputacion, type SaldoAcopio } from "@/services/entregasGranosApi";

const ACOPIADOR: Record<string, string> = { cargill: "Cargill", guazzaroni: "Guazzaroni", lartirigoyen: "Lartirigoyen" };

function Kg({ v, rojo = false }: { v: number; rojo?: boolean }) {
  return <span className={rojo && v < 0 ? "text-status-danger" : undefined}>{formatCantidad(v)}</span>;
}

function Detalle({ fila, idCampania }: { fila: SaldoAcopio; idCampania: number }) {
  const q = useQuery({
    queryKey: ["entregas-granos", "acopio-detalle", fila.acopiador, fila.idGrano, idCampania],
    queryFn: () => fetchDetalleAcopio(fila.acopiador, fila.idGrano, idCampania),
  });
  if (q.isPending) return <p className="p-3 text-xs text-ink-secondary">Cargando…</p>;
  if (q.isError) return <p className="p-3 text-xs text-status-danger">No se pudo traer el detalle.</p>;
  return (
    <div className="grid gap-4 p-3 text-xs md:grid-cols-2">
      <div>
        <h3 className="mb-1 font-medium">Entregas</h3>
        {q.data.entregas.length === 0 ? <p className="text-ink-secondary">Sin entregas.</p> : (
          <ul className="divide-y">
            {q.data.entregas.map((e) => (
              <li key={e.id} className="flex justify-between gap-3 py-1">
                <span>{formatFecha(e.fecha)} · {e.ctg ? `CTG ${e.ctg}` : "Carga manual"} · {e.destino ?? "—"}</span>
                <span className="tabular-nums">{formatCantidad(e.kg)} kg</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <h3 className="mb-1 font-medium">Liquidaciones</h3>
        {q.data.liquidaciones.length === 0 ? <p className="text-ink-secondary">Sin liquidaciones.</p> : (
          <ul className="divide-y">
            {q.data.liquidaciones.map((l) => (
              <li key={l.idVenta} className="flex justify-between gap-3 py-1">
                <Link className="underline" href={`/ventas/granos/${l.idVenta}/editar`}>{formatFecha(l.fecha)} · {l.numero ?? "Sin número"}</Link>
                <span className="tabular-nums">{formatCantidad(l.kg)} kg</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** Grano en acopio (058 US3): entregado − liquidado por acopiador y grano; lo liquidado de más queda marcado. */
export function GranoEnAcopio({ opciones }: { opciones: OpcionesImputacion | undefined }) {
  const [elegida, setElegida] = useState<number | null>(null);
  const [abierta, setAbierta] = useState<string | null>(null);
  const idCampania = elegida ?? opciones?.campaniaActual ?? opciones?.campanias[0]?.id ?? null;
  const q = useQuery({
    queryKey: ["entregas-granos", "acopio", idCampania], queryFn: () => fetchAcopio(idCampania!), enabled: idCampania !== null,
  });
  const filas = q.data ?? [];

  return (
    <div className="space-y-3">
      <label className="flex items-center gap-2 text-sm">
        Campaña
        <select className="rounded-md border px-2 py-1" value={idCampania ?? ""} onChange={(e) => { setElegida(Number(e.target.value)); setAbierta(null); }}>
          {(opciones?.campanias ?? []).map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
        </select>
      </label>
      {idCampania === null || q.isPending ? (
        <p className="text-sm text-ink-secondary">Cargando…</p>
      ) : q.isError ? (
        <p className="text-sm text-status-danger">No se pudo calcular el grano en acopio.</p>
      ) : filas.length === 0 ? (
        <p className="rounded border border-border bg-surface p-3 text-sm">No hay entregas ni liquidaciones en esta campaña.</p>
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="bg-surface-sunken/70 text-left text-xs text-ink-secondary">
              <tr>
                <th className="px-3 py-1.5">Acopiador</th>
                <th className="px-3 py-1.5">Grano</th>
                <th className="px-3 py-1.5 text-right">Entregado kg</th>
                <th className="px-3 py-1.5 text-right">Liquidado kg</th>
                <th className="px-3 py-1.5 text-right">Sin liquidar kg</th>
                <th className="px-3 py-1.5" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {filas.map((f) => {
                const clave = `${f.acopiador}-${f.idGrano}`;
                return (
                  <Fragment key={clave}>
                    <tr className={f.excedido ? "bg-status-danger-bg" : undefined}>
                      <td className="px-3 py-1.5">{ACOPIADOR[f.acopiador] ?? f.acopiador}</td>
                      <td className="px-3 py-1.5">{f.grano}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums"><Kg v={f.kgEntregados} /></td>
                      <td className="px-3 py-1.5 text-right tabular-nums"><Kg v={f.kgLiquidados} /></td>
                      <td className="px-3 py-1.5 text-right font-medium tabular-nums">
                        <Kg v={f.saldo} rojo />
                        {f.excedido && <span className="block text-xs font-normal text-status-danger">Liquidado de más: revisar</span>}
                      </td>
                      <td className="px-3 py-1.5 text-right">
                        <button type="button" className="text-xs underline" onClick={() => setAbierta(abierta === clave ? null : clave)}>
                          {abierta === clave ? "Cerrar" : "Ver detalle"}
                        </button>
                      </td>
                    </tr>
                    {abierta === clave && (
                      <tr><td colSpan={6} className="bg-surface-sunken/30"><Detalle fila={f} idCampania={idCampania} /></td></tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <NotaLinea>{"Saldo según las entregas y las liquidaciones cargadas en el sistema: no descuenta canjes pagados con grano, retiros ni transferencias a terceros. Lo entregado incluye las cargas manuales a estos acopiadores; las entregas a silo y a Bayá Casal no entran en este cuadro."}</NotaLinea>
    </div>
  );
}
