"use client";

import { useQuery } from "@tanstack/react-query";
import { Fragment, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatFechaHora, formatMoneda } from "@/lib/format";
import { planVsReal, simulacionesEscenario, type PlanVsReal } from "@/services/simuladorApi";

import { tituloCorto } from "./datos";

const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";

/** Lo que proyectó una simulación anterior contra lo que pasó, mes a mes, en pesos. */
export function PlanReal({ idEsc }: { idEsc: number }) {
  const sims = useQuery({ queryKey: ["simulador-simulaciones", idEsc], queryFn: () => simulacionesEscenario(idEsc) });
  const [elegida, setElegida] = useState<number | null>(null);
  // Por defecto, la simulación más vieja del mes anterior (o la más vieja que haya).
  const porDefecto = (() => {
    const l = sims.data ?? [];
    const mesActual = new Date().toISOString().slice(0, 7);
    const anteriores = l.filter((s) => String(s.fechaCorte).slice(0, 7) < mesActual);
    return (anteriores[0] ?? l[l.length - 1])?.id ?? null;
  })();
  const idSim = elegida ?? porDefecto;
  const q = useQuery({ queryKey: ["simulador-plan-real", idSim], queryFn: () => planVsReal(idSim!), enabled: idSim !== null });

  if (sims.isLoading) return <LoadingState rows={4} />;
  if (sims.isError) return <ErrorState message="No se pudieron cargar las simulaciones." onRetry={() => sims.refetch()} />;

  return (
    <div className="space-y-3">
      <label className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-ink-secondary">Comparar lo que proyectó la simulación del</span>
        <select className="rounded-md border border-border bg-surface px-2 py-1 text-sm" value={idSim ?? ""} onChange={(e) => setElegida(Number(e.target.value))}>
          {(sims.data ?? []).map((s) => <option key={s.id} value={s.id}>{formatFechaHora(s.ejecutada)}</option>)}
        </select>
        <span className="text-ink-secondary">con lo real.</span>
      </label>
      {q.isLoading && <LoadingState rows={6} />}
      {q.isError && <ErrorState message="No se pudo cargar la comparación." onRetry={() => q.refetch()} />}
      {q.data && !q.data.meses.length && (
        <EmptyState message="Todavía no hay movimientos reales posteriores a esa simulación." detalle="Aparecen cuando se cargan los extractos de los meses siguientes." />
      )}
      {q.data && q.data.meses.length > 0 && (
        <>
          <p className="text-sm text-ink-secondary">
            En pesos. Lo real sale de los extractos cargados{q.data.realHasta ? ` (hasta el ${formatFecha(q.data.realHasta)})` : ""}; en el mes de la simulación cuenta solo lo posterior a ella.
            {" "}Una diferencia positiva es más caja que la proyectada. Las simulaciones nuevas ya usan lo real en los meses cargados.
          </p>
          <MesesPlanReal meses={q.data.meses} />
        </>
      )}
    </div>
  );
}


/** Un cuadro por mes: proyectado, real y diferencia por bloque, con los rubros de cada lado al abrirlo. */
export function MesesPlanReal({ meses }: { meses: PlanVsReal["meses"] }) {
  const [abierta, setAbierta] = useState<string | null>(null);
  return (
    <>
          {meses.map((m) => (
            <section key={m.mes}>
              <h2 className="mb-2 text-sm font-semibold">{tituloCorto(`${m.mes}-01`)}{m.parcial && <span className="ml-2 font-normal text-ink-secondary">(mes en curso: lo real todavía está incompleto)</span>}</h2>
              <div className="overflow-auto rounded border border-border">
                <table className="min-w-full text-sm">
                  <thead className="bg-surface-sunken"><tr>
                    <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Bloque</th>
                    <th scope="col" className={th}>Proyectado</th><th scope="col" className={th}>Real</th><th scope="col" className={th}>Diferencia</th>
                  </tr></thead>
                  <tbody>
                    {m.filas.map((f) => {
                      const k = `${m.mes}|${f.bloque}`;
                      const ver = abierta === k;
                      return (
                        <Fragment key={k}>
                          <tr className="border-b border-border">
                            <th scope="row" className="px-3 py-1 text-left font-normal">
                              <button type="button" className="text-finance hover:underline" aria-expanded={ver} onClick={() => setAbierta(ver ? null : k)}>{f.titulo}</button>
                            </th>
                            <td className={td}>{formatMoneda(f.plan, "Pesos")}</td>
                            <td className={td}>{formatMoneda(f.real, "Pesos")}</td>
                            <td className={`${td} font-medium ${f.diferencia < -0.5 ? "text-status-danger" : ""}`}>{formatMoneda(f.diferencia, "Pesos")}</td>
                          </tr>
                          {ver && (
                            <tr className="border-b border-border bg-surface-sunken/50">
                              <td colSpan={4} className="px-3 py-1.5">
                                <div className="grid gap-4 text-xs sm:grid-cols-2">
                                  <div><div className="mb-1 font-medium">Proyectado</div>
                                    {f.rubrosPlan.length ? f.rubrosPlan.map((r) => <div key={r.rubro} className="flex justify-between gap-3"><span>{r.rubro}</span><span className="tabular-nums">{formatMoneda(r.ars, "Pesos")}</span></div>) : <div className="text-ink-secondary">Nada</div>}
                                  </div>
                                  <div><div className="mb-1 font-medium">Real</div>
                                    {f.rubrosReal.length ? f.rubrosReal.map((r) => <div key={r.rubro} className="flex justify-between gap-3"><span>{r.rubro}</span><span className="tabular-nums">{formatMoneda(r.ars, "Pesos")}</span></div>) : <div className="text-ink-secondary">Nada</div>}
                                  </div>
                                </div>
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                    <tr className="font-medium">
                      <th scope="row" className="px-3 py-1 text-left">Neto del mes</th>
                      <td className={td}>{formatMoneda(m.neto.plan, "Pesos")}</td><td className={td}>{formatMoneda(m.neto.real, "Pesos")}</td>
                      <td className={td}>{formatMoneda(m.neto.diferencia, "Pesos")}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          ))}
    </>
  );
}
