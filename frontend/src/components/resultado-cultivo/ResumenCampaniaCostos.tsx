"use client";
import { NotaLinea } from "@/components/ui/NotaLinea";
import { useQueries, useQuery } from "@tanstack/react-query";

import { Segmentos } from "@/components/ui/Segmentos";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatCantidad, formatMoneda } from "@/lib/format";
import { fetchCampanias, fetchFormularioCostos, fetchResultadoCampania } from "@/services/resultadoCultivoApi";

/** Arranque de "Costo por cultivo" (auditoría de diseño 18/11/2026): la campaña vigente con todos sus cultivos, en vez de una
 * pantalla en blanco. Clic en un cultivo abre el formulario de costos (el de Access, sin cambios). */
export function ResumenCampaniaCostos({ idCampania, onCampania, onCultivo }: {
  idCampania: number | null; onCampania: (id: number) => void; onCultivo: (idCultivo: number, idCampania: number) => void;
}) {
  const cat = useQuery({ queryKey: ["rc-campanias"], queryFn: fetchCampanias });
  const actual = idCampania ?? cat.data?.campaniaActualId ?? null;
  const res = useQuery({ queryKey: ["rc-campania", actual], queryFn: () => fetchResultadoCampania(actual as number), enabled: actual != null });
  const recientes = (cat.data?.campanias ?? []).filter((c) => /^\d{4}\/\d{4}$/.test(c.campania)).sort((a, b) => b.campania.localeCompare(a.campania)).slice(0, 4);
  const porHa = (v: number, ha: number) => (ha > 0 ? v / ha : null);
  // Sergio 31/12/2026: esta pantalla muestra solo el costo de implantación (previo a la cosecha), el mismo que el
  // detalle de cada cultivo; comercialización y demás gastos van en Resultado de cultivo.
  const lista = res.data?.cultivos ?? [];
  const forms = useQueries({ queries: lista.map((c) => ({
    queryKey: ["rc-form-costos", c.idCultivo, res.data?.idCampania],
    queryFn: () => fetchFormularioCostos(c.idCultivo, res.data!.idCampania),
  })) });
  const filas = lista.map((c, i) => {
    const f = forms[i]?.data;
    return { idCultivo: c.idCultivo, cultivo: c.cultivo, ha: c.superficieSembrada,
      pesos: f?.implantacion?.pesos ?? 0, dolares: f?.implantacion?.dolares ?? 0 };
  });
  const cargando = res.isLoading || forms.some((q) => q.isLoading);
  const tot = { ha: filas.reduce((s, f) => s + f.ha, 0), pesos: filas.reduce((s, f) => s + f.pesos, 0), dolares: filas.reduce((s, f) => s + f.dolares, 0) };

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
                <th className="px-3 py-1.5 text-right">Costo $</th><th className="px-3 py-1.5 text-right">Costo us$</th>
                <th className="px-3 py-1.5 text-right">$ / ha</th><th className="px-3 py-1.5 text-right">us$ / ha</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {filas.map((c) => (
                <tr key={c.idCultivo} className="cursor-pointer hover:bg-surface-sunken/60" title="Ver el detalle de costos" onClick={() => onCultivo(c.idCultivo, res.data!.idCampania)}>
                  <td className="px-3 py-1.5 font-medium">{c.cultivo}</td>
                  <td className="px-3 py-1.5 text-right font-data">{formatCantidad(c.ha)}</td>
                  <td className="px-3 py-1.5 text-right font-data">{formatMoneda(c.pesos)}</td>
                  <td className="px-3 py-1.5 text-right font-data">{formatMoneda(c.dolares, "Dolares")}</td>
                  <td className="px-3 py-1.5 text-right font-data text-ink-secondary">{porHa(c.pesos, c.ha) != null ? formatMoneda(porHa(c.pesos, c.ha)!) : "—"}</td>
                  <td className="px-3 py-1.5 text-right font-data text-ink-secondary">{porHa(c.dolares, c.ha) != null ? formatMoneda(porHa(c.dolares, c.ha)!, "Dolares") : "—"}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t border-border font-medium">
              <tr>
                <td className="px-3 py-1.5">Total campaña {res.data.campania}</td>
                <td className="px-3 py-1.5 text-right font-data">{formatCantidad(tot.ha)}</td>
                <td className="px-3 py-1.5 text-right font-data">{formatMoneda(tot.pesos)}</td>
                <td className="px-3 py-1.5 text-right font-data">{formatMoneda(tot.dolares, "Dolares")}</td>
                <td className="px-3 py-1.5 text-right font-data">{porHa(tot.pesos, tot.ha) != null ? formatMoneda(porHa(tot.pesos, tot.ha)!) : "—"}</td>
                <td className="px-3 py-1.5 text-right font-data">{porHa(tot.dolares, tot.ha) != null ? formatMoneda(porHa(tot.dolares, tot.ha)!, "Dolares") : "—"}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      <NotaLinea>{"Costo de implantación (previo a la cosecha). Comercialización y demás gastos, en Resultado de cultivo. Clic en un cultivo para ver sus conceptos."}</NotaLinea>
    </section>
  );
}
