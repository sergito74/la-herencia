"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Segmentos } from "@/components/ui/Segmentos";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { TiraIndicadores } from "@/components/ui/TiraIndicadores";
import { formatFecha, formatMoneda, type MonedaFormato } from "@/lib/format";
import { fetchConciliacionFlujo, type MonedaGanaderia } from "@/services/ganaderiaApi";

/** Año de inicio del último ejercicio cerrado (abril a marzo): hasta marzo, el que terminó el 31/03 del año anterior. */
function ultimoEjercicioCerrado(): number {
  const hoy = new Date();
  return hoy.getMonth() >= 3 ? hoy.getFullYear() - 1 : hoy.getFullYear() - 2;
}

const etiqueta = (anio: number) => `${anio}/${String(anio + 1).slice(-2)}`;

const VALUACION_TEXTO: Record<"confirmada" | "estimada" | "sin_stock", string> = {
  confirmada: "Valuación al cierre confirmada",
  estimada: "Valuación al cierre estimada",
  sin_stock: "Sin stock valuado al cierre",
};

function Importe({ valor, moneda, fuerte }: { valor: number; moneda: MonedaFormato; fuerte?: boolean }) {
  const neg = valor < 0;
  return (
    <span className={`font-data ${neg ? "text-status-danger" : ""} ${fuerte ? "font-semibold" : ""}`}>
      {formatMoneda(valor, moneda)}
    </span>
  );
}

/** 052 E2 FR-023 (T080): conciliación entre resultado ganadero y flujo neto del centro Ganadería (reparto aproximado). */
export function ConciliacionFlujo() {
  const ultimoCerrado = ultimoEjercicioCerrado();
  const [anio, setAnio] = useState<number>(ultimoCerrado);
  const [moneda, setMoneda] = useState<MonedaGanaderia>("ARS");
  const monedaFmt: MonedaFormato = moneda === "USD" ? "Dolares" : "Pesos";

  const q = useQuery({
    queryKey: ["ganaderia", "conciliacion-flujo", anio, moneda],
    queryFn: () => fetchConciliacionFlujo(anio, moneda),
    staleTime: 5 * 60_000,
  });

  const d = q.data;

  return (
    <section aria-label="Conciliación con el flujo" className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <label className="inline-flex items-center gap-2 text-sm text-ink-secondary">
          <span>Ejercicio</span>
          <select
            aria-label="Ejercicio"
            className="rounded-md border border-border bg-surface px-2.5 py-1 text-sm text-ink-primary"
            value={anio}
            onChange={(e) => setAnio(Number(e.target.value))}
          >
            {Array.from({ length: 12 }, (_, i) => ultimoCerrado + 1 - i).map((a) => (
              <option key={a} value={a}>
                Ejercicio {etiqueta(a)}
              </option>
            ))}
          </select>
        </label>
        <Segmentos
          size="sm"
          etiqueta="Moneda de la conciliación"
          valor={moneda}
          onChange={setMoneda}
          opciones={[
            { id: "ARS", label: "$" },
            { id: "USD", label: "us$" },
          ]}
        />
        <span className="rounded-sm bg-status-warning-bg px-2 py-0.5 text-xs font-medium text-status-warning">
          Reparto aproximado
        </span>
        <Link
          href="/finanzas/flujo-caja-rubro?centro=Ganaderia"
          className="ml-auto text-sm text-finance hover:underline"
        >
          Ver flujo de caja de Ganadería
        </Link>
      </div>

      {q.isLoading ? (
        <LoadingState rows={8} />
      ) : q.isError ? (
        <ErrorState
          message="No se pudo armar la conciliación con el flujo de caja."
          onRetry={() => q.refetch()}
        />
      ) : !d || !d.partidas.length ? (
        <EmptyState message="No hay datos para conciliar este ejercicio." />
      ) : (
        <>
          <TiraIndicadores
            items={[
              {
                titulo: "Flujo esperado",
                valor: <Importe valor={d.flujoEsperado} moneda={monedaFmt} fuerte />,
                pie: `Ejercicio ${d.ejercicio}`,
              },
              {
                titulo: "Flujo del centro Ganadería",
                valor: <Importe valor={d.flujoCentro} moneda={monedaFmt} fuerte />,
                pie: d.aproximado ? "Reparto aproximado" : undefined,
              },
              {
                titulo: "Diferencia sin ajuste",
                valor: <Importe valor={d.diferencia} moneda={monedaFmt} fuerte />,
                pie: "Esperado menos flujo del centro",
                aviso: Math.abs(d.diferencia) >= 0.01,
              },
            ]}
          />

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-secondary">
            <span>
              Período: {formatFecha(d.desde)} al {formatFecha(d.hasta)}
            </span>
            <span>{VALUACION_TEXTO[d.valuacion]}</span>
          </div>

          <div className="overflow-auto rounded-md border border-border bg-surface">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-ink-secondary">
                  <th className="px-3 py-1.5 font-medium">Partida</th>
                  <th className="px-3 py-1.5 font-medium">Origen y criterio</th>
                  <th className="px-3 py-1.5 text-right font-medium">
                    Importe ({moneda === "USD" ? "us$" : "$"})
                  </th>
                </tr>
              </thead>
              <tbody>
                {d.partidas.map((p, idx) => (
                  <tr key={p.concepto} className="border-t border-border">
                    <th scope="row" className={`px-3 py-1.5 text-left ${idx === 0 ? "font-semibold" : "font-normal"}`}>
                      {p.concepto}
                    </th>
                    <td className="px-3 py-1.5 text-ink-secondary">{p.origen}</td>
                    <td className="px-3 py-1.5 text-right">
                      <Importe valor={p.importe} moneda={monedaFmt} fuerte={idx === 0} />
                    </td>
                  </tr>
                ))}
                <tr className="border-t-2 border-border bg-surface-sunken/60">
                  <th scope="row" className="px-3 py-1.5 text-left font-semibold">
                    Flujo neto ganadero esperado
                  </th>
                  <td className="px-3 py-1.5 text-ink-secondary">Resultado más partidas sin caja y variación de saldos</td>
                  <td className="px-3 py-1.5 text-right">
                    <Importe valor={d.flujoEsperado} moneda={monedaFmt} fuerte />
                  </td>
                </tr>
                <tr className="border-t border-border bg-surface-sunken/40">
                  <th scope="row" className="px-3 py-1.5 text-left font-semibold">
                    Flujo neto del centro Ganadería (reparto aproximado)
                  </th>
                  <td className="px-3 py-1.5 text-ink-secondary">
                    Cobros y pagos reales asignados al centro Ganadería en el flujo de caja
                  </td>
                  <td className="px-3 py-1.5 text-right">
                    <Importe valor={d.flujoCentro} moneda={monedaFmt} fuerte />
                  </td>
                </tr>
                <tr className="border-t-2 border-ink-primary/40 bg-surface-sunken">
                  <th scope="row" className="px-3 py-1.5 text-left font-semibold">
                    Diferencia sin ajuste
                  </th>
                  <td className="px-3 py-1.5 text-ink-secondary">
                    Queda a la vista sin cuadre automático (IVA, retenciones, reparto aproximado y tiempos de cobro o pago)
                  </td>
                  <td className="px-3 py-1.5 text-right">
                    <Importe valor={d.diferencia} moneda={monedaFmt} fuerte />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          {d.avisos.length > 0 && (
            <ul className="list-disc space-y-0.5 pl-5 text-xs text-ink-muted">
              {d.avisos.map((aviso) => (
                <li key={aviso}>{aviso}</li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
