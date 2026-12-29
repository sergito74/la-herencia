"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatFecha, formatFechaHora, formatMoneda } from "@/lib/format";
import { compararSimulaciones, diferenciasEscenario, type EscenarioLista } from "@/services/simuladorApi";

import { textoValor } from "./PlanillaParametros";

/** Lista de escenarios, comparación de hasta 3 y lo que el escenario elegido cambia respecto del Base. */
export function Escenarios({ escenarios, actual, onElegir }: { escenarios: EscenarioLista[]; actual: number; onElegir: (id: number) => void }) {
  const base = escenarios.find((e) => e.esBase);
  const [marcados, setMarcados] = useState<number[]>(() => [base?.id, actual !== base?.id ? actual : undefined].filter((x): x is number => !!x));
  const sims = marcados.map((id) => escenarios.find((e) => e.id === id)?.idSimulacion).filter((x): x is number => !!x);
  const comp = useQuery({ queryKey: ["simulador-comparar", sims], queryFn: () => compararSimulaciones(sims), enabled: sims.length > 0 });
  const elegido = escenarios.find((e) => e.id === actual);
  const difs = useQuery({ queryKey: ["simulador-diferencias", actual, elegido?.idSimulacion], queryFn: () => diferenciasEscenario(actual),
    enabled: !!elegido && !elegido.esBase });
  const alternar = (id: number) => setMarcados((m) => (m.includes(id) ? m.filter((x) => x !== id) : m.length >= 3 ? m : [...m, id]));
  const baseComp = comp.data?.find((c) => c.esBase);
  const campanias = [...new Set((comp.data ?? []).flatMap((c) => Object.keys(c.resultadoPorCampania)))].sort();
  const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
  const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
  const contraBase = (v: number, b: number | undefined, esBase: boolean) =>
    esBase || b === undefined ? null : <div className="text-[11px] text-ink-secondary">{v - b >= 0 ? "+ " : "- "}{formatMoneda(Math.abs(v - b), "Dolares")} contra el Base</div>;

  return (
    <div className="space-y-3">
      <section>
        <h2 className="mb-2 text-sm font-semibold">Escenarios</h2>
        <p className="mb-2 text-xs text-ink-secondary">Importes en us$, para comparar escenarios sin el efecto de la suba del dólar.</p>
        <div className="overflow-auto rounded border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-sunken">
              <tr>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Comparar</th>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Escenario</th>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Sale de</th>
                <th scope="col" className={th}>Datos cambiados</th>
                <th scope="col" className={th}>Saldo mínimo</th>
                <th scope="col" className={th}>Primer quiebre</th>
                <th scope="col" className={th}>Simulación</th>
              </tr>
            </thead>
            <tbody>
              {escenarios.map((e) => (
                <tr key={e.id} className={`border-b border-border last:border-0 ${e.id === actual ? "bg-finance-light/50" : ""}`}>
                  <td className="px-3 py-1">
                    <input type="checkbox" aria-label={`Comparar ${e.nombre}`} checked={marcados.includes(e.id)} disabled={!e.idSimulacion || (!marcados.includes(e.id) && marcados.length >= 3)}
                      onChange={() => alternar(e.id)} />
                  </td>
                  <th scope="row" className="px-3 py-1 text-left font-normal">
                    <button type="button" className="font-medium text-finance hover:underline" onClick={() => onElegir(e.id)}>{e.nombre}</button>
                    {e.descripcion && <div className="text-xs text-ink-secondary">{e.descripcion}</div>}
                  </th>
                  <td className="px-3 py-1 text-ink-secondary">{e.nombrePadre ?? "—"}</td>
                  <td className={td}>{e.esBase ? "—" : e.cambios}</td>
                  <td className={td}>{e.saldoMinimoUsd !== null ? formatMoneda(e.saldoMinimoUsd, "Dolares") : "—"}</td>
                  <td className={td}>{e.idSimulacion ? (e.fechaPrimerQuiebre ? formatFecha(e.fechaPrimerQuiebre) : "Sin quiebre") : "—"}</td>
                  <td className={`${td} text-ink-secondary`}>{e.ejecutada ? formatFechaHora(e.ejecutada) : <StatusBadge label="Sin calcular" tone="neutral" />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <NotaLinea className="mt-1">{"Se comparan hasta 3 escenarios. Un escenario sin calcular se calcula con Recalcular después de elegirlo."}</NotaLinea>
      </section>

      {sims.length > 0 && (
        <section>
          <h2 className="mb-2 text-sm font-semibold">Comparación (us$)</h2>
          {comp.isLoading && <LoadingState rows={4} />}
          {comp.isError && <ErrorState message="No se pudo cargar la comparación." onRetry={() => comp.refetch()} />}
          {comp.data && (
            <div className="overflow-auto rounded border border-border">
              <table className="min-w-full text-sm">
                <thead className="bg-surface-sunken">
                  <tr>
                    <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Indicador</th>
                    {comp.data.map((c) => <th key={c.idSimulacion} scope="col" className={th}>{c.escenario}</th>)}
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-b border-border">
                    <th scope="row" className="px-3 py-1 text-left font-normal">Saldo mínimo</th>
                    {comp.data.map((c) => <td key={c.idSimulacion} className={td}>{formatMoneda(c.saldoMinimoUsd, "Dolares")}{contraBase(c.saldoMinimoUsd, baseComp?.saldoMinimoUsd, c.esBase)}</td>)}
                  </tr>
                  <tr className="border-b border-border">
                    <th scope="row" className="px-3 py-1 text-left font-normal">Primer quiebre</th>
                    {comp.data.map((c) => <td key={c.idSimulacion} className={td}>{c.fechaPrimerQuiebre ? `${formatFecha(c.fechaPrimerQuiebre)} · faltan ${formatMoneda(c.faltanteArs ?? 0)}` : "Sin quiebre en 5 campañas"}</td>)}
                  </tr>
                  {campanias.map((camp) => (
                    <tr key={camp} className="border-b border-border last:border-0">
                      <th scope="row" className="px-3 py-1 text-left font-normal">Resultado {camp}</th>
                      {comp.data.map((c) => {
                        const v = c.resultadoPorCampania[camp] ?? 0;
                        return <td key={c.idSimulacion} className={td}>{formatMoneda(v, "Dolares")}{contraBase(v, baseComp?.resultadoPorCampania[camp], c.esBase)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {elegido && !elegido.esBase && (
        <section>
          <h2 className="mb-2 text-sm font-semibold">Qué cambia {elegido.nombre} respecto del Base</h2>
          {difs.isLoading && <LoadingState rows={4} />}
          {difs.isError && <ErrorState message="No se pudo cargar el detalle." onRetry={() => difs.refetch()} />}
          {difs.data && !difs.data.length && <EmptyState message="Este escenario todavía no cambió ningún dato del Base." detalle="Los cambios se cargan en la pestaña Parámetros." />}
          {difs.data && difs.data.length > 0 && (
            <div className="overflow-auto rounded border border-border">
              <table className="min-w-full text-sm">
                <thead className="bg-surface-sunken">
                  <tr>
                    <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Dato</th>
                    <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Campaña</th>
                    <th scope="col" className={th}>En el Base</th>
                    <th scope="col" className={th}>En este escenario</th>
                    <th scope="col" className={th}>Mueve el saldo mínimo</th>
                  </tr>
                </thead>
                <tbody>
                  {difs.data.map((d, i) => (
                    <tr key={i} className="border-b border-border last:border-0">
                      <th scope="row" className="px-3 py-1 text-left font-normal">
                        {d.etiqueta}{d.ambitoTexto ? ` · ${d.ambitoTexto}` : ""}
                        {d.heredado && <span className="ml-2 text-xs text-ink-secondary">(viene del escenario del que sale)</span>}
                      </th>
                      <td className="px-3 py-1 text-ink-secondary">{d.campania || "Todas"}</td>
                      <td className={td}>{d.valorBaseTexto ?? <>{textoValor({ valor: d.valorBase, unidad: d.unidad })} {d.unidad.replace("US$", "us$")}</>}</td>
                      <td className={td}>{d.valorTexto ?? <>{textoValor({ valor: d.valor, unidad: d.unidad })} {d.unidad.replace("US$", "us$")}</>}</td>
                      <td className={`${td} font-medium`}>{d.efectoUsd >= 0 ? "+ " : "- "}{formatMoneda(Math.abs(d.efectoUsd), "Dolares")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
