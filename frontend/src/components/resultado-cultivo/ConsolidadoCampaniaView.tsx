"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import Link from "next/link";

import { CultivoChip } from "@/components/cultivos/CultivoChip";
import { KpiCard } from "@/components/ui/KpiCard";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatCantidad, formatMoneda, formatPorcentaje } from "@/lib/format";
import { urlExportarCampania, type ResultadoCampania } from "@/services/resultadoCultivoApi";

export function ConsolidadoCampaniaView({
  datos,
  cargando,
  error,
  onReintentar,
  idCultivoSeleccionado,
  proyectado = true,
}: {
  datos: ResultadoCampania | undefined;
  cargando: boolean;
  error: boolean;
  onReintentar: () => void;
  idCultivoSeleccionado: number | null;
  proyectado?: boolean;
}) {
  if (error) return <ErrorState message="No se pudo cargar el resultado de la campaña." onRetry={onReintentar} />;
  if (cargando) return <LoadingState rows={6} />;
  if (!datos) return <EmptyState message="Elegí una campaña para consultar sus resultados." />;

  const cultivos = idCultivoSeleccionado
    ? datos.cultivos.filter((item) => item.idCultivo === idCultivoSeleccionado)
    : datos.cultivos;
  const sinResultados = datos.cultivos.length === 0;

  return (
    <section aria-label={`Resultado de la campaña ${datos.campania}`}>
      <h2 className="text-sm font-semibold">Campaña {datos.campania}</h2>
      {datos.otrosIngresos && datos.otrosIngresos.length > 0 && (
        <div className="mt-3 rounded border border-border bg-surface p-4">
          <h3 className="font-medium">Otros ingresos</h3>
          <NotaLinea className="mt-1">{"Netos de IVA, por establecimiento. No se reparten a cultivos ni entran en el margen de cultivos."}</NotaLinea>
          <ul className="mt-2 space-y-1 text-sm">
            {datos.otrosIngresos.map((o) => (
              <li key={`${o.concepto}-${o.establecimiento}`} className="flex justify-between gap-4">
                <Link className="text-finance underline" href="/ventas/pastaje">{o.concepto} · {o.establecimiento}</Link>
                <span className="font-data">{formatMoneda(o.netoPesos)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
          {datos.pasaAGanaderia && datos.pasaAGanaderia.items.length > 0 && (
            <div className="mt-3 rounded border border-border bg-surface p-4">
              <h3 className="font-medium">Costos que pasan a Ganadería</h3>
              <NotaLinea className="mt-1">{"Sorgo, maíz diferido, avena, pastura y el maíz picado para silo son forraje de la hacienda: no suman en el resultado agrícola."}</NotaLinea>
              <ul className="mt-2 space-y-1 text-sm">
                {datos.pasaAGanaderia.items.map((i) => (
                  <li key={`${i.cultivo}-${i.concepto}`} className="flex justify-between gap-4">
                    <span>{i.cultivo} · {i.concepto}</span>
                    <span className="font-data">{formatMoneda(i.pesos)} · {formatMoneda(i.dolares, "Dolares")}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 font-data">
                Total: {formatMoneda(datos.pasaAGanaderia.pesos)} · {formatMoneda(datos.pasaAGanaderia.dolares, "Dolares")}
              </p>
            </div>
          )}
          {datos.costoSinClasificar && (
            <div className="mt-3 rounded border border-border bg-surface p-4">
              <h3 className="font-medium">Costos sin clasificar</h3>
              <p className="mt-1 text-sm text-ink-secondary">{datos.costoSinClasificar.motivo}</p>
              <p className="mt-2 font-data">
                {formatMoneda(datos.costoSinClasificar.montoPesos)} · {datos.costoSinClasificar.valuacionDolaresIncompleta ? "Valuación en dólares incompleta" : formatMoneda(datos.costoSinClasificar.montoDolares, "Dolares")}
              </p>
            </div>
          )}
      {sinResultados ? (
        <div className="mt-3">
          <EmptyState message="Esta campaña todavía no tiene información cargada." />
        </div>
      ) : (
        <>
          {datos.costeoDolaresIncompleto && (
            <p role="note" className="mt-3 rounded border border-border bg-surface-sunken p-3 text-sm">
              Costos en dólares parciales: hay costos sin importe histórico en dólares.
              El total, costo por hectárea, margen y rentabilidad en dólares usan solo los importes disponibles y no representan el resultado completo.
            </p>
          )}
          <div className="mt-2 flex min-h-[2rem] flex-wrap items-center gap-x-6 gap-y-1">
            <KpiCard label="Superficie sembrada" value={`${formatCantidad(datos.superficieSembrada)} ha`} />
            <KpiCard
              label={`Superficie cosechada${datos.superficieCosechadaCompleta ? "" : " · parcial"}`}
              value={datos.superficieCosechada === null ? "—" : `${formatCantidad(datos.superficieCosechada)} ha`}
            />
            <KpiCard label="Superficie picada" value={datos.superficiePicada === null ? "—" : `${formatCantidad(datos.superficiePicada)} ha`} />
            <KpiCard label="Costo total · pesos" value={formatMoneda(datos.costoTotalPesos)} />
            <KpiCard label="Costo total · dólares" value={formatMoneda(datos.costoTotalDolares, "Dolares")} />
            <KpiCard
              label="Costo/ha sembrada · pesos"
              value={datos.costoPorHectareaSembradaPesos === null ? "—" : formatMoneda(datos.costoPorHectareaSembradaPesos)}
            />
            <KpiCard
              label="Costo/ha sembrada · dólares"
              value={datos.costoPorHectareaSembradaDolares === null ? "—" : formatMoneda(datos.costoPorHectareaSembradaDolares, "Dolares")}
            />
            <KpiCard
              label="Costo/ha cosechada · pesos"
              value={datos.costoPorHectareaCosechadaPesos === null ? "—" : formatMoneda(datos.costoPorHectareaCosechadaPesos)}
            />
            <KpiCard
              label="Costo/ha cosechada · dólares"
              value={datos.costoPorHectareaCosechadaDolares === null ? "—" : formatMoneda(datos.costoPorHectareaCosechadaDolares, "Dolares")}
            />
            <KpiCard label="Venta neta · pesos" value={formatMoneda(datos.ventaNetaPesos)} />
            <KpiCard label="Venta neta · dólares" value={formatMoneda(datos.ventaNetaDolares, "Dolares")} />
            <KpiCard label="Margen bruto · pesos" value={formatMoneda(datos.margenEconomicoPesos)} />
            <KpiCard label="Margen bruto · dólares" value={formatMoneda(datos.margenEconomicoDolares, "Dolares")} />
            <KpiCard
              label="Rentabilidad · pesos"
              value={datos.rentabilidadEconomicaPesos === null ? "—" : formatPorcentaje(datos.rentabilidadEconomicaPesos)}
            />
            <KpiCard
              label="Rentabilidad · dólares"
              value={datos.rentabilidadEconomicaDolares === null ? "—" : formatPorcentaje(datos.rentabilidadEconomicaDolares)}
            />
            {proyectado && (datos.noLiquidadoPesos !== 0 || datos.noLiquidadoDolares !== 0) && (
              <>
                <KpiCard label="Margen realizado (solo lo liquidado) · pesos" value={formatMoneda(datos.margenBrutoPesos)} />
                <KpiCard label="Margen realizado (solo lo liquidado) · dólares" value={formatMoneda(datos.margenBrutoDolares, "Dolares")} />
              </>
            )}
          </div>

          {proyectado && (datos.noLiquidadoPesos !== 0 || datos.noLiquidadoDolares !== 0) && (
            <p role="note" className="mt-3 rounded border border-border bg-surface-sunken p-3 text-sm">
              El margen incluye {formatMoneda(datos.noLiquidadoDolares, "Dolares")} de grano cosechado y no liquidado
              {datos.hayNoLiquidadoEstimado
                ? " (en silo o en liquidación: estimado al precio neto obtenido; se reemplaza por el real al liquidarse)."
                : " (consumo de la hacienda: lo que nunca se liquidó)."}
              {" "}El margen realizado muestra solo lo liquidado.
            </p>
          )}

          <div className="mt-3 flex justify-end">
            <a className="rounded border border-border bg-surface px-3 py-2 text-sm font-medium text-finance hover:bg-surface-sunken" href={urlExportarCampania(datos.idCampania)}>
              Exportar a Excel
            </a>
          </div>



          <div className="mt-3 rounded border border-border bg-surface">
            <table className="w-full min-w-[760px] border-collapse text-left text-sm">
              <thead className="sticky top-[var(--sticky-top,45px)] z-10 bg-surface-sunken text-xs text-ink-secondary">
                <tr>
                  <th className="px-3 py-1.5">Cultivo</th>
                  <th className="px-3 py-1.5 text-right">Sembrado</th>
                  <th className="px-3 py-1.5 text-right">Costo · $</th>
                  <th className="px-3 py-1.5 text-right">Costo · us$</th>
                  <th className="px-3 py-1.5 text-right">Venta neta · $</th>
                  <th className="px-3 py-1.5 text-right">Venta neta · us$</th>
                  <th className="px-3 py-1.5 text-right" title="Cosechado y no liquidado (silo / en liquidación / consumo hacienda)">Sin liquidar · us$</th>
                  <th className="px-3 py-1.5 text-right">Margen · $</th>
                  <th className="px-3 py-1.5 text-right">Margen · us$</th>
                  <th className="px-3 py-1.5 text-right">Rentab. · us$</th>
                  <th className="px-3 py-1.5">Observación</th>
                </tr>
              </thead>
              <tbody>
                {cultivos.map((cultivo) => (
                  <tr key={cultivo.idCultivo} className="border-t border-border hover:bg-surface-sunken">
                    <td className="px-3 py-1.5 font-medium">
                      <Link
                        className="text-finance underline"
                        href={`/produccion/resultado-cultivo/${datos.idCampania}/${cultivo.idCultivo}`}
                      >
                        <CultivoChip cultivo={cultivo.cultivo} punto />
                      </Link>
                    </td>
                    <td className="px-3 py-1.5 text-right font-data">{formatCantidad(cultivo.superficieSembrada)} ha</td>
                    <td className="px-3 py-1.5 text-right font-data">{formatMoneda(cultivo.costoTotalPesos)}</td>
                    <td className="px-3 py-1.5 text-right font-data">{formatMoneda(cultivo.costoTotalDolares, "Dolares")}</td>
                    <td className="px-3 py-1.5 text-right font-data">{formatMoneda(cultivo.ventaNetaPesos)}</td>
                    <td className="px-3 py-1.5 text-right font-data">{formatMoneda(cultivo.ventaNetaDolares, "Dolares")}</td>
                    <td className="px-3 py-1.5 text-right font-data">{proyectado && cultivo.noLiquidadoKg ? formatMoneda(cultivo.noLiquidadoDolares, "Dolares") : "—"}</td>
                    <td className="px-3 py-1.5 text-right font-data">{formatMoneda(cultivo.margenEconomicoPesos)}</td>
                    <td className="px-3 py-1.5 text-right font-data font-medium">
                      {formatMoneda(cultivo.margenEconomicoDolares, "Dolares")}
                      {proyectado && !!cultivo.noLiquidadoKg && (
                        <div className="text-xs font-normal text-ink-secondary" title="Solo lo liquidado">realizado {formatMoneda(cultivo.margenBrutoDolares, "Dolares")}</div>
                      )}
                    </td>
                    <td className="px-3 py-1.5 text-right font-data">
                      {cultivo.rentabilidadEconomicaDolares == null ? "—" : formatPorcentaje(cultivo.rentabilidadEconomicaDolares)}
                      {proyectado && !!cultivo.noLiquidadoKg && cultivo.rentabilidadDolares != null && (
                        <div className="text-xs text-ink-secondary">realizado {formatPorcentaje(cultivo.rentabilidadDolares)}</div>
                      )}
                    </td>
                    <td className="px-3 py-1.5">
                      <div className="flex flex-wrap gap-1">
                        {cultivo.supCosechaEstimada && (
                          <span title="La superficie cosechada fue estimada automáticamente y necesita revisión.">
                            <StatusBadge label="Cosecha estimada" tone="warning" />
                          </span>
                        )}
                        {cultivo.noLiquidadoEstado === "estimado" && (
                          <span title={`${formatCantidad(cultivo.noLiquidadoKg)} kg cosechados sin liquidar (silo / en liquidación), valorizados al precio neto obtenido. Estimado hasta que se termine de liquidar.`}>
                            <StatusBadge label={`Sin liquidar ${formatPorcentaje(cultivo.noLiquidadoPorcentaje)} · estimado`} tone="warning" />
                          </span>
                        )}
                        {cultivo.noLiquidadoEstado === "consumoHacienda" && (
                          <span title={`${formatCantidad(cultivo.noLiquidadoKg)} kg nunca liquidados: consumo de la hacienda.`}>
                            <StatusBadge label="Consumo hacienda" tone="neutral" />
                          </span>
                        )}
                        {cultivo.advertenciaMargenNoRepresentativo && (
                          <span title="El costo registrado es menor al 20% de la venta neta; el margen puede estar incompleto.">
                            <StatusBadge label="Costos incompletos" tone="warning" />
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {cultivos.length === 0 && (
                  <tr><td colSpan={11} className="px-3 py-4 text-center text-ink-secondary">No hay resultados para ese cultivo.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
