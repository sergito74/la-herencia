"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { GranoEnAcopio } from "@/components/entregas-granos/GranoEnAcopio";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { Button } from "@/components/ui/Button";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { useToast } from "@/components/ui/Toast";
import { formatCantidad, formatFecha } from "@/lib/format";
import {
  cambiarImputacion, confirmarEntrega, fetchOpciones, fetchRevision, leerPortales, quitarEntrega, type EntregaRevision,
} from "@/services/entregasGranosApi";

const ACOPIADOR: Record<string, string> = { cargill: "Cargill", guazzaroni: "Guazzaroni", lartirigoyen: "Lartirigoyen" };
const ESTADO: Record<EntregaRevision["estado"], string> = {
  nueva: "Para revisar", revisada: "Revisada", quitada: "Quitada", anulada_portal: "El acopiador ya no la muestra",
};

const kg = (v: number | null) => (v === null ? "—" : formatCantidad(v));

/** Entregas de granos leídas de los portales de los acopiadores (058): revisar campaña y cultivo antes de darlas por buenas. */
export default function EntregasGranosPage() {
  const [vista, setVista] = useState<"nueva" | "todas" | "acopio">("nueva");
  const { usuario } = useAuth();
  const { showToast } = useToast();
  const qc = useQueryClient();
  const lista = useQuery({ queryKey: ["entregas-granos", vista], queryFn: () => fetchRevision(vista === "acopio" ? "nueva" : vista), enabled: vista !== "acopio" });
  const opciones = useQuery({ queryKey: ["entregas-granos", "opciones"], queryFn: fetchOpciones });

  const refrescar = () => qc.invalidateQueries({ queryKey: ["entregas-granos"] });
  const alFallar = (e: Error) => showToast(e.message || "No se pudo guardar", "danger");
  const cambiar = useMutation({
    mutationFn: (a: { id: number; idCampania?: number; idCultivo?: number }) => cambiarImputacion(a.id, a),
    onSuccess: refrescar, onError: alFallar,
  });
  const confirmar = useMutation({ mutationFn: confirmarEntrega, onSuccess: refrescar, onError: alFallar });
  const quitar = useMutation({
    mutationFn: quitarEntrega, onSuccess: () => { showToast("Entrega quitada de la cosecha", "neutral"); refrescar(); }, onError: alFallar,
  });
  const leer = useMutation({
    mutationFn: leerPortales,
    onSuccess: (r) => showToast(r.encolados.length
      ? "Leyendo los portales de los acopiadores; las entregas nuevas aparecen acá al terminar"
      : "Los portales ya se están leyendo", "neutral"),
    onError: alFallar,
  });

  const filas = lista.data ?? [];
  const total = filas.filter((f) => f.estado !== "quitada" && f.estado !== "anulada_portal").reduce((s, f) => s + f.kgNeto, 0);
  const ocupado = cambiar.isPending || confirmar.isPending || quitar.isPending;

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Entregas de granos"
        ayuda="Descargas que informan los portales de Cargill, Guazzaroni y Lartirigoyen desde la campaña 2026/27. Cada una ya suma en la cosecha con los kilos del portal. Para revisar quedan solo las que el portal no deja imputar solas: soja (primera o segunda), grano sin cultivo y entregas sin mermas informadas. Las entregas a silo y a Bayá Casal se siguen cargando a mano.">
        <Segmentos etiqueta="Entregas" valor={vista} onChange={setVista} size="sm"
          opciones={[{ id: "nueva", label: "Para revisar" }, { id: "todas", label: "Todas" }, { id: "acopio", label: "Grano en acopio" }]} />
        {usuario?.rol === "Administrador" && (
          <Button size="sm" variant="primary" disabled={leer.isPending} onClick={() => leer.mutate()}>Leer portales</Button>
        )}
      </PageHeader>

      {vista === "acopio" ? (
        <GranoEnAcopio opciones={opciones.data} />
      ) : lista.isPending ? (
        <p className="text-sm text-ink-secondary">Cargando…</p>
      ) : lista.isError ? (
        <p className="text-sm text-status-danger">No se pudieron traer las entregas.</p>
      ) : filas.length === 0 ? (
        <p className="rounded border border-border bg-surface p-3 text-sm">{vista === "nueva" ? "No hay entregas para revisar: las leídas de los portales quedaron confirmadas." : "Todavía no se leyeron entregas."}</p>
      ) : (
        <div className="overflow-x-auto rounded border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="bg-surface-sunken/70 text-left text-xs text-ink-secondary">
              <tr>
                <th className="px-3 py-1.5">Fecha</th>
                <th className="px-3 py-1.5">Acopiador</th>
                <th className="px-3 py-1.5">Carta de porte</th>
                <th className="px-3 py-1.5">Grano</th>
                <th className="px-3 py-1.5 text-right">Bruto kg</th>
                <th className="px-3 py-1.5 text-right">Descarga kg</th>
                <th className="px-3 py-1.5 text-right">A liquidar kg</th>
                <th className="px-3 py-1.5">Destino</th>
                <th className="px-3 py-1.5">Campaña</th>
                <th className="px-3 py-1.5">Cultivo</th>
                <th className="px-3 py-1.5" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {filas.map((f) => {
                const editable = f.estado === "nueva" || f.estado === "revisada";
                return (
                  <tr key={f.id} className={f.sinImputar && editable ? "bg-status-warning-bg" : undefined}>
                    <td className="px-3 py-1.5 whitespace-nowrap">{formatFecha(f.fecha)}</td>
                    <td className="px-3 py-1.5">{ACOPIADOR[f.acopiador] ?? f.acopiador}</td>
                    <td className="px-3 py-1.5 whitespace-nowrap">
                      CTG {f.ctg}
                      {f.vinculada && <span className="block text-xs text-ink-secondary">Coincide con una carga manual</span>}
                    </td>
                    <td className="px-3 py-1.5">{f.grano}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{kg(f.kgBruto)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{kg(f.kgDescarga)}</td>
                    <td className="px-3 py-1.5 text-right font-medium tabular-nums">
                      {kg(f.kgNeto)}
                      {f.sinNetoConMermas && <span className="block text-xs font-normal text-status-danger">El acopiador no informó las mermas: es la descarga</span>}
                    </td>
                    <td className="px-3 py-1.5">{f.planta ?? "—"}</td>
                    <td className="px-3 py-1.5">
                      {editable ? (
                        <select className="rounded-md border px-1 py-0.5" value={f.idCampania ?? ""} disabled={ocupado || usuario?.rol === "Lectura"}
                          onChange={(e) => cambiar.mutate({ id: f.id, idCampania: Number(e.target.value) })}>
                          {f.idCampania === null && <option value="">Sin campaña</option>}
                          {(opciones.data?.campanias ?? []).map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                        </select>
                      ) : (f.campania ?? "—")}
                    </td>
                    <td className="px-3 py-1.5">
                      {editable ? (
                        <select className="rounded-md border px-1 py-0.5" value={f.idCultivo ?? ""} disabled={ocupado || usuario?.rol === "Lectura"}
                          onChange={(e) => cambiar.mutate({ id: f.id, idCultivo: Number(e.target.value) })}>
                          {f.idCultivo === null && <option value="">Sin cultivo</option>}
                          {(opciones.data?.cultivos ?? []).map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                        </select>
                      ) : (f.cultivo ?? "—")}
                    </td>
                    <td className="px-3 py-1.5 whitespace-nowrap text-right">
                      {editable ? (
                        <SoloLectura>
                          <span className="inline-flex gap-1">
                            {f.estado === "nueva" && (
                              <Button size="sm" disabled={ocupado || f.sinImputar} onClick={() => confirmar.mutate(f.id)}>Está bien</Button>
                            )}
                            <Button size="sm" variant="ghost" disabled={ocupado}
                              onClick={() => { if (window.confirm("¿Quitar esta entrega de la cosecha? La próxima lectura no la vuelve a cargar.")) quitar.mutate(f.id); }}>
                              Quitar
                            </Button>
                          </span>
                          {vista === "todas" && f.estado === "revisada" && <span className="ml-2 text-xs text-ink-secondary">Revisada</span>}
                        </SoloLectura>
                      ) : (
                        <span className="text-xs text-ink-secondary">{ESTADO[f.estado]}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t bg-surface-sunken/40 font-medium">
                <td className="px-3 py-1.5" colSpan={6}>Total ({filas.length} {filas.length === 1 ? "entrega" : "entregas"})</td>
                <td className="px-3 py-1.5 text-right tabular-nums">{formatCantidad(total)}</td>
                <td colSpan={4} />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </main>
  );
}
