"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { SideDrawer } from "@/components/ui/SideDrawer";
import { ApiError } from "@/services/apiClient";
import { reprogramarTarea, type TareaAgenda } from "@/services/ganaderiaApi";

const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const btnPrimario = "inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm";
const btnSecundario = "h-8 rounded-md border border-border px-3 text-sm text-ink-primary disabled:opacity-50";

/** 053 FR-003/SC-003: reprogramación con motivo obligatorio. Conserva el avance y el historial. */
export function DialogoReprogramar({ tarea, onCerrar }: { tarea: TareaAgenda; onCerrar: () => void }) {
  const qc = useQueryClient();
  const [fechaNueva, setFechaNueva] = useState(tarea.fechaProgramada ?? "");
  const [motivo, setMotivo] = useState("");
  const [mensaje, setMensaje] = useState<string | null>(null);

  const guardar = useMutation({
    mutationFn: () => reprogramarTarea(tarea.idTarea, fechaNueva, motivo.trim()),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["agenda"] });
      onCerrar();
    },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo reprogramar la tarea."),
  });

  const falta = !fechaNueva || !motivo.trim();

  return (
    <SideDrawer open title={`Reprogramar: ${tarea.titulo}`} onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMensaje(null); guardar.mutate(); }}>
        <NotaLinea>{"Mover la fecha conserva el estado de avance, los enlaces y los seguimientos ya registrados. El motivo queda en el historial."}</NotaLinea>
        <label className="block text-sm">Nueva fecha
          <input type="date" className={inputCls} value={fechaNueva}
            onChange={(e) => setFechaNueva(e.target.value)} required /></label>
        <label className="block text-sm">Motivo de la reprogramación
          <textarea className={`${inputCls} min-h-[4rem]`} value={motivo} maxLength={300}
            onChange={(e) => setMotivo(e.target.value)}
            placeholder="Por qué se mueve la fecha (manga ocupada, clima, etc.)" required /></label>
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        <div className="flex gap-2">
          <button type="submit" className={btnPrimario} disabled={falta || guardar.isPending}>Reprogramar</button>
          <button type="button" className={btnSecundario} onClick={onCerrar}>Cancelar</button>
        </div>
      </form>
    </SideDrawer>
  );
}
