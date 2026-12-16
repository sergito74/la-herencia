"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/Button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatFechaHora, formatMoneda } from "@/lib/format";
import { correrBacktest, ultimoBacktest } from "@/services/simuladorApi";

import { tituloCorto } from "./datos";
import { MesesPlanReal } from "./PlanReal";

const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";

/** El simulador corrido como si fuera el 01/07/2025, contra lo que pasó. */
export function Backtest({ puedeEditar }: { puedeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["simulador-backtest"], queryFn: ultimoBacktest });
  const correr = useMutation({ mutationFn: correrBacktest, onSuccess: () => qc.invalidateQueries({ queryKey: ["simulador-backtest"] }) });
  const d = q.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm text-ink-secondary">
          Se corre el simulador como si fuera el 01/07/2025: con el saldo real de ese día, los parámetros que salen de la historia anterior,
          el rodeo de ese momento y el dólar que hubo. Después se compara mes a mes con lo que pasó. No tiene los compromisos de ese momento.
        </p>
        {puedeEditar && <Button variant={d ? "secondary" : "primary"} disabled={correr.isPending} onClick={() => correr.mutate()}>{correr.isPending ? "Corriendo…" : d ? "Volver a correr" : "Correr la prueba"}</Button>}
      </div>
      {correr.isError && <p className="text-sm text-status-danger">No se pudo correr la prueba.</p>}
      {q.isLoading && <LoadingState rows={6} />}
      {q.isError && <ErrorState message="No se pudo cargar la prueba." onRetry={() => q.refetch()} />}
      {!q.isLoading && !d && !q.isError && <EmptyState message="Todavía no se corrió la prueba contra el pasado." />}
      {d && (
        <>
          {d.ejecutada && <p className="text-sm">Corrida el {formatFechaHora(d.ejecutada)}, con lo real hasta el {formatFecha(d.hasta)}.</p>}
          <section>
            <h2 className="mb-2 text-sm font-semibold">Saldo a fin de mes (en pesos)</h2>
            <div className="overflow-auto rounded border border-border">
              <table className="min-w-full text-sm">
                <thead className="bg-surface-sunken"><tr>
                  <th scope="col" className="border-b border-border px-3 py-2 text-left font-medium">Mes</th>
                  <th scope="col" className={th}>Proyectado</th><th scope="col" className={th}>Real</th><th scope="col" className={th}>Diferencia</th>
                </tr></thead>
                <tbody>
                  {d.saldos.map((s) => (
                    <tr key={s.mes} className="border-b border-border last:border-0">
                      <th scope="row" className="px-3 py-1 text-left font-normal">{tituloCorto(`${s.mes}-01`)}</th>
                      <td className={td}>{formatMoneda(s.proyectado, "Pesos")}</td>
                      <td className={td}>{formatMoneda(s.real, "Pesos")}</td>
                      <td className={`${td} font-medium`}>{formatMoneda(s.real - s.proyectado, "Pesos")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <h2 className="text-sm font-semibold">Mes a mes, por bloque y rubro</h2>
          <MesesPlanReal meses={d.meses} />
        </>
      )}
    </div>
  );
}
