"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { SideDrawer } from "@/components/ui/SideDrawer";
import { formatFecha } from "@/lib/format";
import { cerrarTareaTrabajo, fetchActas, type TareaAgenda } from "@/services/ganaderiaApi";

const campo = "w-full rounded-md border border-border bg-surface px-2 py-1";

export function DialogoCierreCampania({ tarea, onCerrar }: { tarea: TareaAgenda; onCerrar: () => void }) {
  const cache = useQueryClient();
  const actas = useQuery({ queryKey: ["sanidad", "actas"], queryFn: fetchActas });
  const [idActa, setIdActa] = useState<number | null>(null);
  const [desde, setDesde] = useState(tarea.ventanaOficialDesde ?? "");
  const [hasta, setHasta] = useState(tarea.ventanaOficialHasta ?? "");
  const [programada, setProgramada] = useState(tarea.fechaProgramada ?? "");
  const opciones = (actas.data?.items ?? []).filter((a) => !a.anulado &&
    (tarea.idEstablecimiento == null || a.idEstablecimiento === tarea.idEstablecimiento));
  const seleccionada = opciones.find((a) => a.idActa === idActa);
  const guardar = useMutation({
    mutationFn: () => cerrarTareaTrabajo(tarea.idTarea, {
      idActa, ventanaOficialDesde: desde, ventanaOficialHasta: hasta, fechaProgramada: programada,
    }),
    onSuccess: () => { cache.invalidateQueries({ queryKey: ["agenda"] }); onCerrar(); },
  });

  return (
    <SideDrawer open title="Cerrar campaña oficial" maxWidthClass="max-w-2xl" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); guardar.mutate(); }}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>Inicio de la ventana oficial
            <input className={campo} type="date" required value={desde} onChange={(e) => setDesde(e.target.value)} />
          </label>
          <label>Fin de la ventana oficial
            <input className={campo} type="date" required min={desde || undefined} value={hasta} onChange={(e) => setHasta(e.target.value)} />
          </label>
        </div>
        <label className="block">Fecha programada
          <input className={campo} type="date" required value={programada} onChange={(e) => setProgramada(e.target.value)} />
        </label>
        <label className="block">Acta registrada
          <select className={campo} required value={idActa ?? ""} onChange={(e) => setIdActa(Number(e.target.value) || null)}>
            <option value="">Elegí un acta</option>
            {opciones.map((a) => <option key={a.idActa} value={a.idActa}>{formatFecha(a.fecha)} · {a.respaldo ?? "Acta de vacunación"} · {a.cabezas} cabezas</option>)}
          </select>
        </label>
        {actas.isError && <p role="alert">No se pudieron cargar las actas.</p>}
        {!actas.isLoading && !actas.isError && !opciones.length &&
          <p>Primero registrá el acta en <Link className="text-finance underline" href="/ganaderia/sanidad">Sanidad</Link>.</p>}
        {seleccionada && <p>Fecha efectiva según el acta · {formatFecha(seleccionada.fecha)}</p>}
        {guardar.error && <p role="alert" className="text-status-danger">{guardar.error.message}</p>}
        <button className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm"
          disabled={!seleccionada || !desde || !hasta || !programada || guardar.isPending}>Cerrar campaña</button>
      </form>
    </SideDrawer>
  );
}
