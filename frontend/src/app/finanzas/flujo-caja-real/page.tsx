"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { AplicarPagoPanel } from "@/components/aplicaciones-pago/AplicarPagoPanel";
import { TablaFlujoCaja } from "@/components/flujo-caja/TablaFlujoCaja";
import { RangoFechas, type Rango } from "@/components/ui/RangoFechas";
import { Segmentos } from "@/components/ui/Segmentos";
import { LoadingState } from "@/components/ui/States";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { formatFecha, formatMonto } from "@/lib/format";
import { fetchDetalle, fetchResumen, type Granularidad } from "@/services/flujoCajaApi";

export default function FlujoCajaRealPage() {
  const [granularidad, setGranularidad] = useState<Granularidad>("mensual");
  // Sin rango elegido, el servidor muestra los últimos 2 años (como antes).
  const [rango, setRango] = useState<Rango>({ desde: "", hasta: "" });
  const [detalle, setDetalle] = useState<{ periodo: string; banco?: string; numeroCuenta?: string } | null>(null);

  const resumen = useQuery({
    queryKey: ["flujo-caja-resumen", granularidad, rango],
    queryFn: () => fetchResumen({ granularidad, fechaDesde: rango.desde || undefined, fechaHasta: rango.hasta || undefined }),
  });

  const rangoDetalle = detalle ? rangoDelPeriodo(detalle.periodo, granularidad) : null;
  const [aplicando, setAplicando] = useState<{ origenMovimiento: string; idMovimientoOrigen: number } | null>(null);

  const detalleQuery = useQuery({
    queryKey: ["flujo-caja-detalle", detalle],
    queryFn: () =>
      fetchDetalle({
        fechaDesde: rangoDetalle!.desde,
        fechaHasta: rangoDetalle!.hasta,
        banco: detalle?.banco,
        numeroCuenta: detalle?.numeroCuenta,
      }),
    enabled: detalle !== null,
  });

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Flujo de caja real" ayuda="Movimientos bancarios reales (BNA + Galicia + Cajas en Efectivo) agregados por período, sin transferencias entre cuentas propias ni movimientos de inversión financiera mezclados en el neto." />

      <div className="flex min-h-[2.125rem] flex-wrap items-center gap-3">
        <RangoFechas etiqueta="Período" valor={rango} onChange={setRango} />
        <div className="inline-flex items-center gap-1.5">
          <span className="whitespace-nowrap text-xs font-medium text-ink-secondary">Ver por</span>
          <Segmentos etiqueta="Agrupar por" valor={granularidad} onChange={setGranularidad}
            opciones={[{ id: "mensual", label: "Mes" }, { id: "semanal", label: "Semana" }]} />
        </div>
      </div>

      <div className="mt-2">
        {resumen.isLoading && <LoadingState rows={6} />}
        {resumen.isError && <p className="text-sm text-status-danger">No se pudo cargar el flujo de caja.</p>}
        {resumen.data && (
          <TablaFlujoCaja
            periodos={resumen.data.periodos}
            ultimaCarga={resumen.data.ultimaCarga}
            onVerDetalle={(periodo, cuenta) =>
              setDetalle({ periodo, banco: cuenta?.banco, numeroCuenta: cuenta?.numeroCuenta })
            }
          />
        )}
      </div>

      <SideDrawer
        open={detalle !== null}
        onClose={() => setDetalle(null)}
        title={detalle ? `Movimientos — ${detalle.periodo}${detalle.numeroCuenta ? ` · ${detalle.numeroCuenta}` : ""}` : ""}
      >
        {detalleQuery.isLoading && <p className="px-4 py-3 text-sm text-ink-secondary">Cargando…</p>}
        {detalleQuery.data && (
          <ul className="divide-y divide-border">
            {detalleQuery.data.movimientos.map((m, i) => (
              <li key={i} className="px-4 py-2 text-sm">
                <div className="flex items-center justify-between">
                  <span>{formatFecha(m.fecha)}</span>
                  <span className={m.importe < 0 ? "text-status-danger" : undefined}>{formatMonto(m.importe)}</span>
                </div>
                <p className="text-xs text-ink-secondary">
                  {m.concepto || "—"} {m.contacto ? `· ${m.contacto}` : ""}
                  {m.esInterno && " · movimiento interno"}
                </p>
                {!m.esInterno && m.origenMovimiento && m.idMovimientoOrigen != null && (
                  <button
                    type="button"
                    className="mt-1 text-xs text-agro underline"
                    onClick={() => setAplicando({ origenMovimiento: m.origenMovimiento!, idMovimientoOrigen: m.idMovimientoOrigen! })}
                  >
                    Aplicar a factura/venta…
                  </button>
                )}
              </li>
            ))}
            {detalleQuery.data.movimientos.length === 0 && (
              <li className="px-4 py-3 text-sm text-ink-secondary">Sin movimientos.</li>
            )}
          </ul>
        )}
      </SideDrawer>

      <SideDrawer open={aplicando !== null} onClose={() => setAplicando(null)} title="Aplicar pago/cobro">
        {aplicando && (
          <div className="p-4">
            <AplicarPagoPanel
              origenMovimiento={aplicando.origenMovimiento}
              idMovimientoOrigen={aplicando.idMovimientoOrigen}
              onAplicado={() => setAplicando(null)}
            />
          </div>
        )}
      </SideDrawer>
    </main>
  );
}

/** Convierte la clave de período ("2026-07" o "2026-W30") en un rango de
 * fechas concreto para pedir el detalle (US5). */
function rangoDelPeriodo(periodo: string, granularidad: Granularidad): { desde: string; hasta: string } {
  if (granularidad === "semanal") {
    const [anioStr, semanaStr] = periodo.split("-W");
    const anio = Number(anioStr);
    const semana = Number(semanaStr);
    const primerDiaAnio = new Date(Date.UTC(anio, 0, 1));
    const diasHastaSemana = (semana - 1) * 7 - (primerDiaAnio.getUTCDay() || 7) + 1;
    const desde = new Date(primerDiaAnio);
    desde.setUTCDate(primerDiaAnio.getUTCDate() + diasHastaSemana);
    const hasta = new Date(desde);
    hasta.setUTCDate(desde.getUTCDate() + 6);
    return { desde: desde.toISOString().slice(0, 10), hasta: hasta.toISOString().slice(0, 10) };
  }
  const [anio, mes] = periodo.split("-").map(Number);
  const desde = new Date(Date.UTC(anio, mes - 1, 1));
  const hasta = new Date(Date.UTC(anio, mes, 0));
  return { desde: desde.toISOString().slice(0, 10), hasta: hasta.toISOString().slice(0, 10) };
}
