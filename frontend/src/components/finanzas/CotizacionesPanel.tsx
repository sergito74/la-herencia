"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { Button } from "@/components/ui/Button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { SoloLectura } from "@/components/auth/SoloLectura";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatCantidad, formatFecha, formatMoneda, formatMonto } from "@/lib/format";
import { TiraIndicadores } from "@/components/ui/TiraIndicadores";
import { actualizarCotizaciones, fetchCotizaciones, type CotizacionDia } from "@/services/cotizacionesApi";

const DIAS_SEMANA = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"];

export function CotizacionesPanel() {
  const queryClient = useQueryClient();
  const [periodo, setPeriodo] = useState(() => new Date().toISOString().slice(0, 7));

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["cotizaciones", periodo],
    queryFn: () => fetchCotizaciones({ mes: periodo }),
  });

  const act = useMutation({
    mutationFn: actualizarCotizaciones,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cotizaciones"] });
      queryClient.invalidateQueries({ queryKey: ["pastaje"] });
    },
  });

  // Cálculo de promedios mensuales
  const valoresInmag = (data ?? []).map((c) => c.inmag).filter((v): v is number => v !== null && v > 0);
  const promedioInmag = valoresInmag.length > 0 ? valoresInmag.reduce((a, b) => a + b, 0) / valoresInmag.length : null;

  const valoresDolar = (data ?? []).map((c) => c.dolarPromedioBillete).filter((v): v is number => v !== null && v > 0);
  const promedioDolar = valoresDolar.length > 0 ? valoresDolar.reduce((a, b) => a + b, 0) / valoresDolar.length : null;

  return (
    <div className="space-y-3">
      <PageHeader titulo="Cotizaciones — Dólar BNA e Índice INMAG"
        ayuda="Series históricas oficiales utilizadas para la valuación de cuentas de socios, pastaje y operaciones.">
        <label className="flex items-center gap-2 text-sm text-ink-secondary">
          Mes
          <input
            type="month"
            className="h-8 rounded-md border border-border bg-surface px-2 text-sm text-ink-primary"
            value={periodo}
            onChange={(e) => setPeriodo(e.target.value)}
          />
        </label>
        <SoloLectura>
          <Button variant="primary" disabled={act.isPending} onClick={() => act.mutate()}>
            {act.isPending ? "Sincronizando…" : "Actualizar ahora"}
          </Button>
        </SoloLectura>
      </PageHeader>

      <div className="max-w-3xl">
        <TiraIndicadores items={[
          { titulo: "INMAG promedio del mes", valor: promedioInmag !== null ? `$ ${formatMonto(promedioInmag, 3)}` : "—", pie: `${valoresInmag.length} días con cotización` },
          { titulo: "Dólar BNA billete, promedio del mes", valor: promedioDolar !== null ? formatMoneda(promedioDolar) : "—", pie: "días hábiles bancarios" },
        ]} />
      </div>

      {act.data && (
        <div className="text-xs text-status-success">
          {act.data.mensaje}
        </div>
      )}

      {act.error && (
        <div className="rounded-md border border-status-danger/40 bg-status-danger/10 p-3 text-sm text-status-danger">
          Error al sincronizar: {(act.error as Error).message}
        </div>
      )}

      {isLoading && <LoadingState />}
      {isError && <ErrorState message={(error as Error).message} onRetry={() => refetch()} />}

      {data && (
        <div className="overflow-auto max-h-[calc(100vh-7rem)] rounded-md border border-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 z-10 border-b border-border bg-surface-sunken text-xs font-semibold text-ink-secondary">
              <tr>
                <th className="px-3 py-1.5">Fecha</th>
                <th className="px-3 py-1.5 text-right">Dólar Billete (Compra)</th>
                <th className="px-3 py-1.5 text-right">Dólar Billete (Venta)</th>
                <th className="px-3 py-1.5 text-right">Dólar Promedio</th>
                <th className="px-3 py-1.5 text-right">Dólar Divisa (Compra)</th>
                <th className="px-3 py-1.5 text-right">Dólar Divisa (Venta)</th>
                <th className="px-3 py-1.5 text-right">INMAG $/kg</th>
                <th className="px-3 py-1.5 text-right">Cabezas MAG</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {data.map((c) => {
                const diaIdx = new Date(`${c.fecha}T12:00:00`).getDay();
                const esFinDeSemana = diaIdx === 0 || diaIdx === 6;

                return (
                  <tr
                    key={c.fecha}
                    className={esFinDeSemana ? "bg-surface-sunken/40 text-ink-secondary" : "hover:bg-surface-sunken/20"}
                  >
                    <td className="px-3 py-1.5 whitespace-nowrap">
                      <span className="font-medium text-ink-primary">{formatFecha(c.fecha)}</span>
                      <span className="ml-2 text-xs text-ink-secondary">({DIAS_SEMANA[diaIdx]})</span>
                    </td>
                    <td className="px-3 py-1.5 text-right font-data tabular-nums">
                      {c.dolarCompraBillete != null ? formatMoneda(c.dolarCompraBillete) : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data tabular-nums">
                      {c.dolarVentaBillete != null ? formatMoneda(c.dolarVentaBillete) : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data font-semibold text-ink-primary tabular-nums">
                      {c.dolarPromedioBillete != null ? formatMoneda(c.dolarPromedioBillete) : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data tabular-nums">
                      {c.dolarCompraDivisa != null ? formatMoneda(c.dolarCompraDivisa) : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data tabular-nums">
                      {c.dolarVentaDivisa != null ? formatMoneda(c.dolarVentaDivisa) : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data font-semibold text-agro tabular-nums">
                      {c.inmag != null ? `$ ${formatMonto(c.inmag, 3)}` : "—"}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data tabular-nums">
                      {c.cabezasIngresadas != null && c.cabezasIngresadas > 0
                        ? formatCantidad(c.cabezasIngresadas)
                        : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
