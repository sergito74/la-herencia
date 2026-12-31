"use client";
import { useQueries, useQuery } from "@tanstack/react-query";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { Segmentos } from "@/components/ui/Segmentos";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatCantidad, formatMoneda, formatPorcentaje } from "@/lib/format";
import { fetchCampanias, fetchFormularioResultados, fetchResultadoCampania } from "@/services/resultadoCultivoApi";

/** Resumen de la campaña (Sergio 31/12/2026): reemplaza «Toda la campaña». Cada fila sale del mismo cálculo que el
 * detalle del cultivo (proyectado o realizado), así el resumen y el detalle dan igual. Clic en un cultivo abre su detalle. */
export function ResumenCampaniaResultados({ idCampania, proyectado, onCampania, onCultivo }: {
  idCampania: number | null; proyectado: boolean; onCampania: (id: number) => void; onCultivo: (idCultivo: number, idCampania: number) => void;
}) {
  const cat = useQuery({ queryKey: ["rc-campanias"], queryFn: fetchCampanias });
  const actual = idCampania ?? cat.data?.campaniaActualId ?? null;
  const res = useQuery({ queryKey: ["rc-campania", actual], queryFn: () => fetchResultadoCampania(actual as number), enabled: actual != null });
  const recientes = (cat.data?.campanias ?? []).filter((c) => /^\d{4}\/\d{4}$/.test(c.campania)).sort((a, b) => b.campania.localeCompare(a.campania)).slice(0, 4);
  const lista = res.data?.cultivos ?? [];
  const alcance = proyectado ? "proyectado" : "realizado";
  const forms = useQueries({ queries: lista.map((c) => ({
    queryKey: ["access-resultados", c.idCultivo, res.data?.idCampania, alcance],
    queryFn: () => fetchFormularioResultados(c.idCultivo, res.data!.idCampania, proyectado),
  })) });
  const filas = lista.map((c, i) => {
    const f = forms[i]?.data;
    return {
      idCultivo: c.idCultivo, cultivo: c.cultivo, ha: f?.superficieSembrada ?? c.superficieSembrada,
      costo: f?.totalCostos?.dolares ?? 0, ingreso: f?.totalVentaNeta?.dolares ?? 0,
      margenP: f?.margenBruto?.pesos ?? 0, margenD: f?.margenBruto?.dolares ?? 0,
      sinLiquidar: proyectado && f?.noLiquidado?.estado === "estimado" ? f.noLiquidado.kg : 0,
      estimado: proyectado && (!!f?.cosechaEstimada || f?.noLiquidado?.estado === "estimado"),
    };
  });
  const cargando = res.isLoading || forms.some((q) => q.isLoading);
  const tot = filas.reduce((t, f) => ({ ha: t.ha + f.ha, costo: t.costo + f.costo, ingreso: t.ingreso + f.ingreso, margenP: t.margenP + f.margenP, margenD: t.margenD + f.margenD }),
    { ha: 0, costo: 0, ingreso: 0, margenP: 0, margenD: 0 });
  const neg = (v: number) => (v < 0 ? " text-status-danger" : "");
  const celda = "px-3 py-1.5 text-right font-data";
  const fila = (f: { ha: number; costo: number; ingreso: number; margenP: number; margenD: number }) => (
    <>
      <td className={celda}>{formatCantidad(f.ha)}</td>
      <td className={celda}>{formatMoneda(f.costo, "Dolares")}</td>
      <td className={celda}>{formatMoneda(f.ingreso, "Dolares")}</td>
      <td className={celda + neg(f.margenP)}>{formatMoneda(f.margenP)}</td>
      <td className={celda + neg(f.margenD)}>{formatMoneda(f.margenD, "Dolares")}</td>
      <td className={celda + neg(f.margenD)}>{f.ha > 0 ? formatMoneda(f.margenD / f.ha, "Dolares") : "—"}</td>
      <td className={celda + neg(f.margenD)}>{f.costo ? formatPorcentaje(f.margenD / f.costo) : "—"}</td>
    </>
  );

  return (
    <section className="space-y-3">
      {recientes.length > 0 && actual != null && (
        <Segmentos<string> etiqueta="Campaña" valor={String(actual)} onChange={(v) => onCampania(Number(v))}
          opciones={recientes.map((c) => ({ id: String(c.idCampania), label: c.campania }))} />
      )}
      {cargando ? <LoadingState rows={5} /> : res.isError ? <ErrorState message="No se pudo calcular la campaña." onRetry={() => res.refetch()} /> : res.data && (
        <div className="rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="sticky top-[var(--sticky-top,45px)] z-10 bg-surface-sunken text-xs text-ink-secondary">
              <tr>
                <th className="px-3 py-1.5 text-left">Cultivo</th><th className="px-3 py-1.5 text-right">Ha sembradas</th>
                <th className="px-3 py-1.5 text-right">Costos us$</th><th className="px-3 py-1.5 text-right">Venta neta us$</th>
                <th className="px-3 py-1.5 text-right">Margen $</th><th className="px-3 py-1.5 text-right">Margen us$</th>
                <th className="px-3 py-1.5 text-right">MB us$ / ha</th><th className="px-3 py-1.5 text-right">Rentab. us$</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {filas.map((f) => (
                <tr key={f.idCultivo} className="cursor-pointer hover:bg-surface-sunken/60" title="Ver el detalle del cultivo" onClick={() => onCultivo(f.idCultivo, res.data!.idCampania)}>
                  <td className="px-3 py-1.5 font-medium">
                    {f.cultivo}
                    {f.estimado && <span className="ml-2 rounded bg-status-warning-bg px-1.5 text-[11px] font-normal text-ink-secondary">con estimaciones</span>}
                  </td>
                  {fila(f)}
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t border-border font-medium">
              <tr><td className="px-3 py-1.5">Total campaña {res.data.campania}</td>{fila(tot)}</tr>
            </tfoot>
          </table>
        </div>
      )}
      <NotaLinea>{proyectado
        ? "Margen proyectado: lo realizado más la estimación de lo pendiente. Clic en un cultivo para ver su detalle."
        : "Margen realizado: solo lo facturado y liquidado. Clic en un cultivo para ver su detalle."}</NotaLinea>
    </section>
  );
}
