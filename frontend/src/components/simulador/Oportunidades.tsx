"use client";

import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/Button";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatFecha, formatMoneda, formatNumero } from "@/lib/format";
import { oportunidadesSimulacion, type Oportunidad } from "@/services/simuladorApi";

const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const thL = "whitespace-nowrap border-b border-border px-3 py-2 text-left font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
const tdL = "px-3 py-1 text-left";

const dif = (v: number) => {
  if (Math.abs(v) < 0.5) return <span className="text-ink-secondary">sin cambio</span>;
  return <span className={v < 0 ? "text-status-danger" : ""}>{`${v > 0 ? "+ " : "- "}${formatMoneda(Math.abs(v), "Dolares")}`}</span>;
};

/** Comparaciones explícitas contra el escenario: cada alternativa con su diferencia de resultado por campaña y de saldo mínimo. */
export function Oportunidades({ idSim, onIrASupuestos }: { idSim: number; onIrASupuestos: () => void }) {
  const q = useQuery({ queryKey: ["simulador-oportunidades", idSim], queryFn: () => oportunidadesSimulacion(idSim), staleTime: Infinity });

  if (q.isLoading) return <><LoadingState rows={6} /><p className="text-sm text-ink-secondary">Se recalcula la simulación con cada alternativa: la primera vez del día tarda alrededor de un minuto.</p></>;
  if (q.isError) return <ErrorState message="No se pudieron calcular las oportunidades." onRetry={() => q.refetch()} />;
  const ops = q.data?.oportunidades ?? [];
  return (
    <div className="space-y-6">
      <p className="text-sm">
        Cada alternativa se compara contra este escenario. El resultado es antes de Ganancias, por campaña según cuándo entra o sale la plata;
        el saldo mínimo ya incluye los impuestos. Positivo es mejor que el escenario.
      </p>
      {ops.length === 0 && <p className="text-sm text-ink-secondary">No hay comparaciones para este escenario.</p>}
      {ops.map((o) => <Tarjeta key={o.id} o={o} onIrASupuestos={onIrASupuestos} />)}
    </div>
  );
}

function Tarjeta({ o, onIrASupuestos }: { o: Oportunidad; onIrASupuestos: () => void }) {
  const camps = [...new Set(o.alternativas.flatMap((a) => Object.keys(a.resultadoUsd)))].sort();
  return (
    <section className="space-y-2 rounded border border-border p-4">
      <h3 className="font-medium">{o.titulo}{o.campania ? ` · ${o.campania}` : ""}</h3>
      <p className="text-sm">{o.pregunta}</p>
      {o.tabla && (
        <div className="overflow-x-auto">
          <table className="text-sm">
            <caption className="pb-1 text-left text-xs text-ink-secondary">Margen por hectárea de cada cultivo</caption>
            <thead><tr><th className={thL}>Cultivo</th><th className={th}>Ha</th><th className={th}>Rinde (qq/ha)</th><th className={th}>Precio (us$/t)</th><th className={th}>Venta por ha</th><th className={th}>Costo por ha</th><th className={th}>Margen por ha</th><th className={th}>Se cobra</th></tr></thead>
            <tbody>
              {o.tabla.map((t) => (
                <tr key={t.cultivo}>
                  <td className={tdL}>{t.nombre}</td><td className={td}>{formatNumero(t.ha, { max: 1 })}</td><td className={td}>{formatNumero(t.rinde, { max: 1 })}</td>
                  <td className={td}>{formatNumero(t.precio, { max: 0 })}</td><td className={td}>{formatMoneda(t.ingresoHa, "Dolares")}</td>
                  <td className={td}>{formatMoneda(t.costoHa, "Dolares")}</td><td className={`${td} font-medium`}>{formatMoneda(t.margenHa, "Dolares")}</td>
                  <td className={td}>{formatFecha(t.fechaVenta)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="text-sm">
          <thead>
            <tr>
              <th className={thL}>Alternativa</th>
              {camps.map((c) => <th key={c} className={th}>Resultado {c}</th>)}
              <th className={th}>Resultado total</th><th className={th}>Saldo mínimo</th><th className={th}>Primer quiebre</th>
            </tr>
          </thead>
          <tbody>
            {o.alternativas.map((a) => (
              <tr key={a.nombre} className="align-top">
                <td className={tdL}><div className="font-medium">{a.nombre}</div><div className="text-xs text-ink-secondary">{a.detalle}</div></td>
                {camps.map((c) => <td key={c} className={td}>{dif(a.resultadoUsd[c] ?? 0)}</td>)}
                <td className={`${td} font-medium`}>{dif(a.totalUsd)}</td>
                <td className={td}>{dif(a.saldoMinimoUsd)}</td>
                <td className={td}>{a.primerQuiebre ? formatFecha(a.primerQuiebre) : "no hay"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-ink-secondary">{o.nota}</p>
      {o.supuestos.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
          {o.supuestos.map((s) => (
            <span key={s.clave} className="flex items-center gap-1">{s.texto}{s.aCompletar && <StatusBadge label="A completar" tone="warning" />}</span>
          ))}
          <Button size="sm" variant="ghost" onClick={onIrASupuestos}>Cambiar supuestos</Button>
        </div>
      )}
    </section>
  );
}
