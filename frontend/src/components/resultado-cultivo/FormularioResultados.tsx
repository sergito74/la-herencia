"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Callout } from "@/components/ui/Callout";
import { Segmentos } from "@/components/ui/Segmentos";
import { NotaLinea } from "@/components/ui/NotaLinea";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { TiraIndicadores, type Indicador } from "@/components/ui/TiraIndicadores";
import { formatCantidad, formatFecha, formatNumero } from "@/lib/format";
import { fetchFormularioResultados, marcarLiquidacionTerminada, type FormularioResultados as Datos, type ParMonto } from "@/services/resultadoCultivoApi";

import { ar, celdaNum, TablaCostosDirectos, Titulo, us } from "./FormularioAccess";

const neg = (v: number | undefined, t: string) => <span className={v != null && v < 0 ? "text-status-danger" : undefined}>{t}</span>;
const par = (m: ParMonto | undefined) => <>{neg(m?.pesos, ar(m?.pesos))} · {neg(m?.dolares, us(m?.dolares))}</>;
const parPct = (m: ParMonto | undefined) => <>{neg(m?.pesos, pct(m?.pesos))} · {neg(m?.dolares, pct(m?.dolares))}</>;

const pct = (v: number | undefined) => (v == null ? "—" : `${formatNumero(v * 100, { min: 2, max: 2 })} %`);
const kg = (v: number | undefined) => (v == null ? "—" : `${formatNumero(v, { max: 0 })} kg`);

function Bloque({ titulo, children, className = "" }: { titulo?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-md border border-border bg-surface ${className}`}>
      {titulo && <h3 className="border-b border-border bg-surface-sunken px-3 py-1.5 text-sm font-semibold">{titulo}</h3>}
      {children}
    </section>
  );
}

function FilaMonto({ label, m, fuerte, signo = "" }: { label: string; m: ParMonto | undefined; fuerte?: boolean; signo?: string }) {
  return (
    <tr className={`border-b border-border ${fuerte ? "bg-surface-sunken font-semibold" : ""}`}>
      <td className="px-2 py-1">{signo && <span className="mr-1 text-ink-muted">{signo}</span>}{label}</td>
      <td className={celdaNum}>{ar(m?.pesos)}</td>
      <td className={celdaNum}>{us(m?.dolares)}</td>
    </tr>
  );
}

/** 20/11/2026: el grano que queda en silo es fusible para la hacienda; el sobrante se liquida después.
 * Mientras no se termina de liquidar, lo no liquidado es estimado; al terminar, queda como consumo de la hacienda. */
function AvisoNoLiquidado({ d, idCultivo, idCampania }: { d: Datos; idCultivo: number; idCampania: number }) {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (terminada: boolean) => marcarLiquidacionTerminada(idCultivo, idCampania, terminada),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["access-resultados"] }).then(() => qc.invalidateQueries({ queryKey: ["resultado-cultivo"] })),
  });
  const n = d.noLiquidado;
  if (!n || !n.kg) return null;
  const estimado = n.estado === "estimado";
  const v = d.valorizacionNoLiquidado;
  const acop = (a: string) => a.charAt(0).toUpperCase() + a.slice(1);
  const contratos = v?.criterio === "contrato" ? v.contratos ?? [] : [];
  const precio = contratos.length
    ? `${contratos.map((c) => `${formatCantidad(c.kg)} kg al precio del contrato ${c.contrato} de ${acop(c.acopiador)} (${us(c.precioTn)}/tn${c.lugar ? ` en ${c.lugar}` : ""}) menos gastos de comercialización = ${us(c.netoTn)}/tn`).join("; ")}${n.kg > contratos.reduce((t, c) => t + c.kg, 0) ? `; el resto al precio neto de las ventas propias, ${us(d.precioNetoTn)}/tn` : ""}`
    : v?.criterio === "mercado"
    ? `a precio de mercado: pizarra Rosario del ${formatFecha(v.fechaPizarra ?? null)} ${us(v.pizarraDolaresTn)}/tn (BNA ${formatNumero(v.tc ?? 0, { min: 2, max: 2 })}) menos ${pct(v.gastosComercializacion)} de gastos de comercialización (historia de ${v.gastosBase}) = ${us(d.precioNetoTn)}/tn`
    : v?.criterio === "sinPrecio"
      ? "sin precio: no hay ventas propias ni pizarra de Rosario para este grano"
      : `al precio neto de las ventas propias de la campaña, ${us(d.precioNetoTn)}/tn`;
  const boton = (estimado || n.motivoTerminada === "marcada") && (
    <Button size="sm" disabled={m.isPending} onClick={() => m.mutate(estimado)}>
      {estimado ? "Liquidación terminada (silo en cero)" : "Deshacer: todavía queda por liquidar"}
    </Button>
  );
  return estimado ? (
    <Callout tono="aviso" titulo={`${kg(n.kg)} sin liquidar (${pct(n.porcentaje)} de lo cosechado)`}
      resumen={contratos.length ? `al precio de ${contratos.length === 1 ? "su contrato" : "sus contratos"}, neto ${contratos.map((c) => `${us(c.netoTn)}/tn`).join(" y ")} (estimado)` : `valorizados a ${us(d.precioNetoTn)}/tn (estimado)`} accion={boton}>
      <p className="text-ink-secondary">En silo o en liquidación, valorizados {precio}. El margen económico los incluye; el realizado, no. Al liquidarse se reemplazan por el precio real.</p>
    </Callout>
  ) : (
    <Callout tono="info" titulo={`Liquidación terminada${n.fechaLiquidacionTerminada ? ` el ${formatFecha(n.fechaLiquidacionTerminada)}` : ""}`}
      resumen={`${kg(n.kg)} sin liquidar quedan como consumo de la hacienda`} accion={boton}>
      <p className="text-ink-secondary">Los {kg(n.kg)} que nunca se liquidaron quedan como consumo de la hacienda (costo de alimentación de ganadería), valorizados {precio}.</p>
    </Callout>
  );
}

function produccion(d: Datos): Indicador[] {
  const marca = d.superficieSembradaTeorica ? "teórica" : d.superficieSembradaSegunCosecha ? "según cosecha" : d.noSembrado ? "no sembrado" : undefined;
  const sinLiq = d.noLiquidado?.estado === "consumoHacienda" ? "Consumo hacienda" : d.noLiquidado?.estado === "estimado" ? "Sin liquidar" : "Consumida";
  return [
    { titulo: "Cultivo", valor: <Titulo cultivo={d.cultivo} campania={d.campania} /> },
    { titulo: "Período", valor: `${formatFecha(d.fechaInicio ?? null).slice(0, 5)} – ${formatFecha(d.fechaFin ?? null).slice(0, 5)}`, pie: `${d.ocupacionDias ?? "—"} días` },
    { titulo: "Sup. afectada", valor: `${formatCantidad(d.superficieAfectada ?? 0)} ha` },
    { titulo: "Sup. sembrada", valor: `${formatCantidad(d.superficieSembrada ?? 0)} ha`, pie: marca, aviso: !!marca },
    ...(d.aprovechamiento != null ? [{ titulo: "Aprovechamiento", valor: `${formatCantidad(d.aprovechamiento * 100)} %` }] : []),
    { titulo: "Sup. cosechada", valor: `${formatCantidad(d.superficieCosechada ?? 0)} ha` },
    { titulo: "Sup. picada", valor: `${formatCantidad(d.superficiePicada ?? 0)} ha` },
    { titulo: "Cosechado", valor: kg(d.cantidadCosechada) },
    { titulo: "Vendido", valor: kg(d.cantidadVendida) },
    { titulo: sinLiq, valor: kg(d.cantidadConsumida), aviso: d.noLiquidado?.estado === "estimado" },
    { titulo: "Rinde", valor: `${kg(d.rinde)}/ha`, pie: `indiferencia ${kg(d.rindeIndiferencia)}/ha` },
  ];
}

function resultado(d: Datos): Indicador[] {
  const parcial = !!d.noLiquidado?.kg && d.proyectado !== false;
  return [
    { titulo: d.proyectado === false ? "Margen bruto realizado" : parcial || d.cosechaEstimada ? "Margen bruto proyectado" : "Margen bruto", valor: par(d.margenBruto) },
    ...(parcial ? [{ titulo: "Margen realizado", valor: par(d.margenRealizado) }] : []),
    { titulo: "MB / ha", valor: par(d.margenBrutoHa) },
    { titulo: "Rentabilidad", valor: parPct(d.rentabilidad) },
    ...(parcial ? [{ titulo: "Rentab. realizada", valor: parPct(d.rentabilidadRealizada) }] : []),
    { titulo: "Renta anual", valor: parPct(d.rentaAnual) },
    { titulo: "Vol. indiferencia", valor: kg(d.volumenIndiferencia) },
  ];
}

/** Resultado de un cultivo con el diseño y los cálculos del formulario FrmResultados de Access. */
export function FormularioResultados({ idCultivo, idCampania }: { idCultivo: number; idCampania: number }) {
  // 31/12/2026 (Sergio): ver lo realizado solo, o lo realizado más la estimación de lo pendiente (cosecha sin
  // facturar, grano sin liquidar) para anticipar el resultado cuando esté todo facturado y liquidado.
  const [alcance, setAlcance] = useState<"proyectado" | "realizado">("proyectado");
  const { data: d, isLoading, isError, refetch } = useQuery({
    queryKey: ["access-resultados", idCultivo, idCampania, alcance],
    queryFn: () => fetchFormularioResultados(idCultivo, idCampania, alcance === "proyectado"),
  });
  const selector = (
    <Segmentos etiqueta="Resultado" size="sm" valor={alcance} onChange={setAlcance}
      opciones={[{ id: "proyectado", label: "Proyectado" }, { id: "realizado", label: "Realizado" }]} />
  );
  if (isLoading) return <div className="space-y-3">{selector}<LoadingState /></div>;
  if (isError || !d) return <ErrorState message="No se pudo calcular el resultado." onRetry={refetch} />;
  if (d.aviso) return <p className="text-sm text-status-warning">{d.aviso}</p>;
  const pendiente = d.noLiquidado?.estado === "estimado" ? d.noLiquidado.kg : 0;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        {selector}
        <span className="text-xs text-ink-secondary">
          {alcance === "proyectado"
            ? "Lo realizado más la estimación de lo pendiente: resultado esperado cuando esté todo facturado y liquidado."
            : "Solo lo facturado y liquidado, sin estimaciones."}
        </span>
      </div>
      {alcance === "proyectado" ? <AvisoNoLiquidado d={d} idCultivo={idCultivo} idCampania={idCampania} />
        : pendiente > 0 && <Callout tono="info" titulo={`${kg(pendiente)} sin liquidar no se incluyen`} resumen="se ven valorizados en Proyectado" />}

      <TiraIndicadores ajustar items={produccion(d)} />
      <TiraIndicadores ajustar items={resultado(d)} />
      {d.cosechaEstimada && (
        <NotaLinea>{`Cosecha estimada, falta la factura: ${us(d.cosechaEstimada.dolaresHa)}/ha (promedio de ${d.cosechaEstimada.campanias.map((c) => c.campania).reverse().join(", ")}) × ${formatCantidad(d.cosechaEstimada.ha)} ha${d.superficieCosechada ? "" : " sembradas"}. Se reemplaza al cargar la factura.`}</NotaLinea>
      )}

      <div className="grid gap-3 xl:grid-cols-[minmax(0,6fr)_minmax(0,5fr)]">
        <TablaCostosDirectos filas={d.costosDirectos ?? []} totales={[
          { label: "Costos Implantación", monto: d.implantacion },
          { label: "Costo Implantación Silo", monto: d.silo, sinHa: true },
          { label: d.cosechaEstimada ? "Costos Cosecha (estimado)" : "Costos Cosecha", monto: d.cosecha },
          { label: "Totales Costos Cultivo Agrícola", monto: d.totalCostos, fuerte: true },
        ]} />

        <Bloque titulo="Ventas">
          <p className="flex justify-end gap-2 border-b border-border px-3 py-1 text-sm">
            <span className="text-ink-secondary">Precio Neto (Tn)</span><strong className="tabular-nums">{us(d.precioNetoTn)}</strong>
          </p>
          <table className="w-full text-sm">
            <thead className="sticky top-[var(--sticky-top,45px)] z-10 text-xs text-ink-secondary bg-surface">
              <tr className="border-b border-border"><th /><th className="px-2 py-1 text-right font-medium">AR$</th><th className="px-2 py-1 text-right font-medium">US$</th></tr>
            </thead>
            <tbody>
              <FilaMonto label="Venta Bruta" m={d.ventaBruta} />
              <FilaMonto label="Bonificaciones y Ajustes" m={d.bonificaciones} />
              <FilaMonto label="Total Ventas" m={d.totalVentas} fuerte />
              <tr><td colSpan={3} className="bg-surface-sunken px-2 py-1 text-xs font-semibold text-ink-secondary">Deducciones y Gastos Liquidaciones</td></tr>
              {(d.deducciones ?? []).map((x) => (
                <tr key={x.detalle} className="border-b border-border text-ink-secondary">
                  <td className="py-0.5 pl-5 pr-2">{x.detalle}</td><td className={celdaNum}>{ar(x.pesos)}</td><td className={celdaNum}>{us(x.dolares)}</td>
                </tr>
              ))}
              <tr><td colSpan={3} className="bg-surface-sunken px-2 py-1 text-xs font-semibold text-ink-secondary">Gastos</td></tr>
              {(d.gastos ?? []).map((x) => (
                <tr key={x.concepto} className="border-b border-border text-ink-secondary">
                  <td className="py-0.5 pl-5 pr-2">{x.concepto}</td><td className={celdaNum}>{ar(x.pesos)}</td><td className={celdaNum}>{us(x.dolares)}</td>
                </tr>
              ))}
              {!d.gastos?.length && <tr><td colSpan={3} className="py-0.5 pl-5 text-ink-muted">—</td></tr>}
              <FilaMonto label="Total Deducciones y gastos" m={d.totalDeducciones} signo="−" />
              <FilaMonto label="Recupero por seguro" m={d.recuperoSeguro} signo="+" />
              <FilaMonto label={d.noLiquidado?.estado === "consumoHacienda" ? "Consumo de la hacienda (sin liquidar)" : d.noLiquidado?.estado === "estimado" ? "Sin liquidar: silo / en liquidación (estimado)" : "Producción No comercializada"} m={d.produccionNoComercializada} signo="+" />
              <FilaMonto label="Total Venta Neta" m={d.totalVentaNeta} fuerte />
            </tbody>
          </table>
        </Bloque>
      </div>
    </div>
  );
}
