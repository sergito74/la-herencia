"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Segmentos } from "@/components/ui/Segmentos";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda, formatMontoCorto } from "@/lib/format";
import { sensibilidadSimulacion } from "@/services/simuladorApi";

const ANCHO = 960;
const FILA = 34;
const IZQ = 220;
const DER = 24;

const signo = (v: number) => (Math.abs(v) < 0.5 ? "sin cambio" : `${v > 0 ? "+ " : "- "}${formatMoneda(Math.abs(v), "Dolares")}`);

/** Tornado: cuánto mueve el saldo mínimo cada dato principal si sube o baja un mismo porcentaje. SVG propio. */
export function Sensibilidad({ idSim }: { idSim: number }) {
  const [pct, setPct] = useState("10");
  const q = useQuery({ queryKey: ["simulador-sensibilidad", idSim, pct], queryFn: () => sensibilidadSimulacion(idSim, Number(pct)), staleTime: Infinity });
  const d = q.data;
  const max = d ? Math.max(1, ...d.filas.flatMap((f) => [Math.abs(f.menos), Math.abs(f.mas)])) : 1;
  const centro = IZQ + (ANCHO - IZQ - DER) / 2;
  const escala = (ANCHO - IZQ - DER) / 2 / max;
  const alto = d ? d.filas.length * FILA + 40 : 0;

  return (
    <div className="space-y-3">
      <div>
        <span className="mb-1 block text-xs font-medium text-ink-secondary">Cuánto sube o baja cada dato</span>
        <Segmentos etiqueta="Variación" valor={pct} onChange={setPct} opciones={[{ id: "10", label: "10 %" }, { id: "20", label: "20 %" }, { id: "30", label: "30 %" }]} />
      </div>
      {q.isLoading && <LoadingState rows={6} />}
      {q.isError && <ErrorState message="No se pudo calcular la sensibilidad." onRetry={() => q.refetch()} />}
      {d && (
        <>
          <p className="text-sm">
            Saldo mínimo de esta simulación: <span className="font-medium">{formatMoneda(d.saldoMinimoUsd, "Dolares")}</span>.
            {" "}Cada barra muestra cuánto cambia si ese dato baja (barra clara) o sube (barra oscura) un {d.pct} %, dejando todo lo demás igual.
            {" "}La suba del dólar y la inflación, que ya son tasas por mes, se mueven {d.pct / 10} punto{d.pct === 10 ? "" : "s"} por mes.
            {" "}{d.quiebre ? `Hoy la caja baja del colchón el ${formatFecha(d.quiebre)}.` : "Hoy la caja no baja del colchón."}
          </p>
          <svg viewBox={`0 0 ${ANCHO} ${alto}`} className="w-full" role="img" aria-label={`Sensibilidad del saldo mínimo a una variación de ${d.pct} %`}>
            <line x1={centro} x2={centro} y1={8} y2={alto - 24} className="stroke-ink-primary" />
            {[-max, -max / 2, max / 2, max].map((v) => (
              <text key={v} x={centro + v * escala} y={alto - 8} textAnchor="middle" className="fill-ink-secondary text-[11px]">{formatMontoCorto(v)}</text>
            ))}
            {d.filas.map((f, i) => {
              const y = 12 + i * FILA;
              const barra = (v: number, oscura: boolean, dy: number) => {
                const w = Math.abs(v) * escala;
                return (
                  <g>
                    <rect x={v < 0 ? centro - w : centro} y={y + dy} width={Math.max(w, 0.5)} height={12}
                      className={v < 0 ? (oscura ? "fill-status-danger" : "fill-status-danger-bg") : (oscura ? "fill-finance" : "fill-finance-light")} />
                    {Math.abs(v) >= 0.5 && (
                      <text x={v < 0 ? centro - w - 4 : centro + w + 4} y={y + dy + 10} textAnchor={v < 0 ? "end" : "start"}
                        className="fill-ink-secondary text-[10px]">{`${v > 0 ? "+" : "−"}${formatMontoCorto(Math.abs(v))}`}</text>
                    )}
                  </g>
                );
              };
              return (
                <g key={f.etiqueta}>
                  <title>{`${f.etiqueta}: si baja ${f.variacion}, ${signo(f.menos)}; si sube ${f.variacion}, ${signo(f.mas)}`}</title>
                  <text x={IZQ - 10} y={y + 17} textAnchor="end" className="fill-ink-primary text-[12px]">{f.etiqueta}</text>
                  {barra(f.menos, false, 2)}
                  {barra(f.mas, true, 16)}
                </g>
              );
            })}
          </svg>
          <table className="min-w-full text-sm">
            <caption className="sr-only">Efecto en el saldo mínimo</caption>
            <thead className="bg-surface-sunken">
              <tr>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Dato</th>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-right font-medium">Variación</th>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-right font-medium">Si baja</th>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-right font-medium">Si sube</th>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-right font-medium">Baja del colchón (si baja / si sube)</th>
              </tr>
            </thead>
            <tbody>
              {d.filas.map((f) => (
                <tr key={f.etiqueta} className="border-b border-border last:border-0">
                  <th scope="row" className="px-3 py-1 text-left font-normal">{f.etiqueta}</th>
                  <td className="px-3 py-1 text-right">{f.variacion}</td>
                  <td className="px-3 py-1 text-right tabular-nums">{signo(f.menos)}</td>
                  <td className="px-3 py-1 text-right tabular-nums">{signo(f.mas)}</td>
                  <td className="px-3 py-1 text-right tabular-nums">{f.quiebreMenos ? formatFecha(f.quiebreMenos) : "Nunca"} / {f.quiebreMas ? formatFecha(f.quiebreMas) : "Nunca"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <NotaLinea>{"Una mejora que llega después del peor momento de la caja no lo cambia: por eso algunos datos solo mueven el saldo mínimo hacia abajo."}</NotaLinea>
        </>
      )}
    </div>
  );
}
