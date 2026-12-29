"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { NumberInput } from "@/components/ui/NumberInput";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { formatFecha } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import { cerrarTareaTrabajo, fetchFacturasVeterinario, type TareaAgenda } from "@/services/ganaderiaApi";

const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const btnPrimario = "inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm";
const btnSecundario = "h-8 rounded-md border border-border px-3 text-sm text-ink-primary disabled:opacity-50";

type ObservadoEditable = {
  clave: number;
  caravana: string;
  cuig: string;
  motivo: string;
  resultado: string;
  destino: string;
  responsable: string;
  fechaObjetivo: string;
};

const hoy = () => new Date().toISOString().slice(0, 10);

/** 053 US1/FR-005: cierre de un trabajo veterinario enlazando (sin duplicar) a `GanTrabajoVeterinario` del 052,
 * con resultado agregado (aptos/observados) y cada observado como seguimiento sobre `GanObservado`. */
export function DialogoCierreTrabajo({ tarea, onCerrar }: { tarea: TareaAgenda; onCerrar: () => void }) {
  const esDestete = tarea.tipoRecorrido === "destete";
  const esTacto = tarea.subtipoTrabajo === "Tacto";
  const [fechaIdentificacion, setFechaIdentificacion] = useState(tarea.fechaIdentificacion ?? "");
  const qc = useQueryClient();
  const facturasQ = useQuery({ queryKey: ["sanidad", "facturas-veterinario"], queryFn: fetchFacturasVeterinario, enabled: !esDestete });

  const [fechaEfectiva, setFechaEfectiva] = useState(hoy());
  const [cabezas, setCabezas] = useState<number | null>(tarea.cabezas);
  const [resultadoPositivo, setResultadoPositivo] = useState<number | null>(null);
  const [resultadoNegativo, setResultadoNegativo] = useState<number | null>(null);
  const [detalle, setDetalle] = useState("");
  const [idCompra, setIdCompra] = useState<number | null>(null);
  const [constanciaSigsa, setConstanciaSigsa] = useState(tarea.constanciaSigsa ?? "");
  const [identificacionElectronica, setIdentificacionElectronica] = useState(tarea.identificacionElectronica);
  const [observados, setObservados] = useState<ObservadoEditable[]>([]);
  const [mensaje, setMensaje] = useState<string | null>(null);

  const seqRef = useRef(0);
  const nuevoObservado = (): ObservadoEditable => ({
    clave: ++seqRef.current, caravana: "", cuig: "", motivo: "", resultado: "", destino: "",
    responsable: tarea.responsable, fechaObjetivo: "",
  });

  const guardar = useMutation({
    mutationFn: () => cerrarTareaTrabajo(tarea.idTarea, {
      fechaEfectiva,
      fechaIdentificacion: esDestete ? fechaIdentificacion : null,
      cabezas,
      resultadoPositivo,
      resultadoNegativo,
      detalle: detalle.trim() || null,
      idCompra,
      constanciaSigsa: constanciaSigsa.trim() || null,
      identificacionElectronica,
      observados: observados.map((o) => ({
        caravana: o.caravana.trim(),
        cuig: o.cuig.trim() || null,
        motivo: o.motivo.trim(),
        resultado: o.resultado.trim() || null,
        destino: o.destino.trim() || null,
        responsable: o.responsable.trim() || null,
        fechaObjetivo: o.fechaObjetivo || null,
      })),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["agenda"] });
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      onCerrar();
    },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo cerrar la tarea."),
  });

  const observadoIncompleto = observados.some((o) => !o.caravana.trim() || !o.motivo.trim());
  const falta = !fechaEfectiva || (esDestete ? !fechaIdentificacion || !constanciaSigsa.trim()
    : !cabezas || cabezas <= 0 || observadoIncompleto);
  const facturas = facturasQ.data?.items ?? [];

  return (
    <SideDrawer open title={`Cerrar: ${tarea.titulo}`} maxWidthClass="max-w-2xl" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMensaje(null); guardar.mutate(); }}>
        {esDestete ? (
          <div className="space-y-3">
            <label className="block text-sm">Fecha del destete
              <input type="date" className={inputCls} value={fechaEfectiva}
                onChange={(e) => setFechaEfectiva(e.target.value)} required /></label>
            <label className="block text-sm">Fecha de identificación electrónica
              <input type="date" className={inputCls} value={fechaIdentificacion}
                onChange={(e) => setFechaIdentificacion(e.target.value)} required /></label>
            <label className="block text-sm">Constancia SIGSA
              <input className={inputCls} value={constanciaSigsa} maxLength={200}
                onChange={(e) => setConstanciaSigsa(e.target.value)} required /></label>
          </div>
        ) : <>
        <p className="text-sm text-ink-secondary">
          El resultado queda registrado en Sanidad. Los animales observados quedan en seguimiento.
        </p>

        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm">Fecha efectiva
            <input type="date" className={inputCls} value={fechaEfectiva}
              onChange={(e) => setFechaEfectiva(e.target.value)} required /></label>
          <label className="block text-sm">Cabezas trabajadas
            <NumberInput value={cabezas} onChange={setCabezas} className={inputCls} required /></label>
          <label className="block text-sm">{esTacto ? "Preñadas" : "Aptos"}
            <NumberInput value={resultadoPositivo} onChange={setResultadoPositivo} className={inputCls} /></label>
          <label className="block text-sm">{esTacto ? "Vacías" : "Observados"}
            <NumberInput value={resultadoNegativo} onChange={setResultadoNegativo} className={inputCls} /></label>
        </div>

        <label className="block text-sm">Factura del veterinario (opcional)
          <select className={inputCls} value={idCompra ?? ""}
            onChange={(e) => setIdCompra(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Sin factura</option>
            {facturas.map((f) => (
              <option key={f.idCompra} value={f.idCompra}>
                {(f.numeroDocumento ?? "s/nº")} · {formatFecha(f.fecha)}
                {f.importe != null ? ` · ${f.moneda ?? ""} ${f.importe}` : ""}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm">Detalle
          <textarea className={`${inputCls} min-h-[3rem]`} value={detalle} maxLength={300}
            onChange={(e) => setDetalle(e.target.value)} placeholder="Observaciones del trabajo" /></label>

        <div className="grid grid-cols-2 items-end gap-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={identificacionElectronica}
              onChange={(e) => setIdentificacionElectronica(e.target.checked)} />
            Identificación electrónica
          </label>
          <label className="block text-sm">Constancia SIGSA
            <input className={inputCls} value={constanciaSigsa} maxLength={200}
              onChange={(e) => setConstanciaSigsa(e.target.value)} placeholder="Nº o referencia" /></label>
        </div>

        <section className="space-y-2 border-t border-border pt-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Animales observados (seguimiento)</h3>
            <button type="button" className="text-sm text-finance hover:underline"
              onClick={() => setObservados((os) => [...os, nuevoObservado()])}>Agregar observado</button>
          </div>
          {observados.length === 0 && (
            <p className="text-xs text-ink-secondary">Sin observados: todos aptos.</p>
          )}
          {observados.map((o) => (
            <div key={o.clave} className="space-y-2 rounded-md border border-border p-2">
              <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
                <label className="block text-xs">Caravana
                  <input className={inputCls} value={o.caravana}
                    onChange={(e) => setObservados((os) => os.map((x) => x.clave === o.clave ? { ...x, caravana: e.target.value } : x))} required /></label>
                <label className="block text-xs">CUIG
                  <input className={inputCls} value={o.cuig}
                    onChange={(e) => setObservados((os) => os.map((x) => x.clave === o.clave ? { ...x, cuig: e.target.value } : x))} /></label>
                <button type="button" aria-label="Quitar observado" className="h-8 px-2 text-sm text-status-danger"
                  onClick={() => setObservados((os) => os.filter((x) => x.clave !== o.clave))}>×</button>
              </div>
              <label className="block text-xs">Motivo
                <input className={inputCls} value={o.motivo}
                  onChange={(e) => setObservados((os) => os.map((x) => x.clave === o.clave ? { ...x, motivo: e.target.value } : x))} required /></label>
              <div className="grid grid-cols-2 gap-2">
                <label className="block text-xs">Responsable del seguimiento
                  <input className={inputCls} value={o.responsable}
                    onChange={(e) => setObservados((os) => os.map((x) => x.clave === o.clave ? { ...x, responsable: e.target.value } : x))} /></label>
                <label className="block text-xs">Fecha objetivo
                  <input type="date" className={inputCls} value={o.fechaObjetivo}
                    onChange={(e) => setObservados((os) => os.map((x) => x.clave === o.clave ? { ...x, fechaObjetivo: e.target.value } : x))} /></label>
              </div>
            </div>
          ))}
        </section>

        </>}
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        <div className="flex gap-2">
          <button type="submit" className={btnPrimario} disabled={falta || guardar.isPending}>Cerrar tarea</button>
          <button type="button" className={btnSecundario} onClick={onCerrar}>Cancelar</button>
        </div>
      </form>
    </SideDrawer>
  );
}
