"use client";

import { useState } from "react";

import { ApiError } from "@/services/apiClient";
import { crearTipoLabor, type TipoLabor } from "@/services/ordenesApi";
import { useToast } from "@/components/ui/Toast";

/** Alta de un nuevo Tipo de Labor (Historia 7): catálogo administrable, no
 * hardcodeado en el código (FR-010). */
export function TipoLaborAdmin({ tiposLabor, onCreado }: { tiposLabor: TipoLabor[]; onCreado: () => void }) {
  const { showToast } = useToast();
  const [nombre, setNombre] = useState("");
  const [guardando, setGuardando] = useState(false);

  async function agregar() {
    if (!nombre.trim()) return;
    setGuardando(true);
    try {
      await crearTipoLabor(nombre.trim());
      showToast("Tipo de labor agregado.", "success");
      setNombre("");
      onCreado();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "No se pudo agregar el tipo de labor.", "danger");
    } finally {
      setGuardando(false);
    }
  }

  return (
    <div>
      <ul className="mb-3 columns-2 text-sm">
        {tiposLabor.map((t) => (
          <li key={t.idTipoLabor} className="py-0.5">{t.nombre}</li>
        ))}
      </ul>
      <div className="flex items-end gap-2">
        <label className="text-sm">
          Nuevo tipo de labor
          <input className="mt-1 block rounded-md border border-border px-2 py-1" value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="ej. Cosecha" />
        </label>
        <button type="button" onClick={agregar} disabled={guardando || !nombre.trim()} className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm">
          Agregar
        </button>
      </div>
    </div>
  );
}
