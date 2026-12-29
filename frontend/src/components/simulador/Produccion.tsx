"use client";

import { formatNumero } from "@/lib/format";
import type { ParametroSim, Simulacion } from "@/services/simuladorApi";

import { tituloMes } from "./datos";

/** Producción supuesta (solo lectura): lotes con hectáreas, rinde y toneladas, y el rodeo por categoría mes a mes. */
export function Produccion({ parametros, rodeo }: { parametros: ParametroSim[]; rodeo?: Simulacion["rodeo"] }) {
  const categorias = [...new Set((rodeo ?? []).flatMap((r) => Object.keys(r.categorias)))];
  const campanias = [...new Set(parametros.filter((p) => p.campania).map((p) => p.campania))].sort();
  const valor = (clave: string, ambito: string, c: string) => parametros.find((p) => p.clave === clave && p.ambito === ambito && p.campania === c)?.valor ?? null;
  const cultivos = [...new Map(parametros.filter((p) => p.clave === "agri.ha").map((p) => [p.ambito, p.ambitoTexto])).entries()];
  const nombreCultivo = (texto: string) => texto.split(" · ")[1] ?? texto;
  const porCultivo = [...new Set(cultivos.map(([, t]) => nombreCultivo(t)))].sort();
  const celda = (v: number | null, max = 1) => (v === null ? "—" : formatNumero(v, { max }));
  const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
  const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";

  return (
    <div className="space-y-3">
      <section>
        <h2 className="mb-2 text-sm font-semibold">Agricultura</h2>
        <div className="overflow-auto rounded border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-sunken">
              <tr>
                <th scope="col" className="border-b border-border px-3 py-1.5 text-left font-medium">Lote y cultivo</th>
                {campanias.map((c) => <th key={c} scope="col" className={th}>{c}<div className="text-[11px] font-normal text-ink-secondary">ha · qq/ha · t</div></th>)}
              </tr>
            </thead>
            <tbody>
              {cultivos.map(([amb, nombre]) => (
                <tr key={amb} className="border-b border-border last:border-0">
                  <th scope="row" className="px-3 py-1 text-left font-normal">{nombre}</th>
                  {campanias.map((c) => {
                    const ha = valor("agri.ha", amb, c), r = valor("agri.rinde", amb, c);
                    return <td key={c} className={td}>{celda(ha)} · {celda(r)} · {ha && r ? formatNumero((ha * r) / 10, { max: 0 }) : "—"}</td>;
                  })}
                </tr>
              ))}
              {porCultivo.map((nombre) => (
                <tr key={nombre} className="border-b border-border bg-surface-sunken/60">
                  <th scope="row" className="px-3 py-1 text-left font-medium">Total {nombre}</th>
                  {campanias.map((c) => {
                    const lotes = cultivos.filter(([, t]) => nombreCultivo(t) === nombre);
                    const ha = lotes.reduce((s, [a]) => s + (valor("agri.ha", a, c) ?? 0), 0);
                    const t = lotes.reduce((s, [a]) => s + ((valor("agri.ha", a, c) ?? 0) * (valor("agri.rinde", a, c) ?? 0)) / 10, 0);
                    return <td key={c} className={td}>{celda(ha)} · {ha && t ? formatNumero((t * 10) / ha, { max: 1 }) : "—"} · {t ? formatNumero(t, { max: 0 }) : "—"}</td>;
                  })}
                </tr>
              ))}
              <tr className="bg-surface-sunken font-semibold">
                <th scope="row" className="px-3 py-1 text-left">Total ha</th>
                {campanias.map((c) => <td key={c} className={td}>{formatNumero(cultivos.reduce((s, [a]) => s + (valor("agri.ha", a, c) ?? 0), 0), { max: 1 })}</td>)}
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2 className="mb-2 text-sm font-semibold">Hacienda, mes a mes</h2>
        {!rodeo?.length ? <p className="text-sm text-ink-secondary">No hay recuento de hacienda para proyectar el rodeo.</p> : (
          <div className="max-h-[60vh] overflow-auto rounded border border-border">
            <table className="min-w-full border-separate border-spacing-0 text-sm">
              <caption className="sr-only">Cabezas por categoría al cierre de cada mes</caption>
              <thead className="sticky top-0 z-20 bg-surface-sunken">
                <tr>
                  <th scope="col" className="sticky left-0 z-30 min-w-52 border-b border-border bg-surface-sunken px-3 py-1.5 text-left font-medium">Categoría (cabezas)</th>
                  {rodeo.map((r) => <th key={r.mes} scope="col" className={th}>{tituloMes(r.mes)}</th>)}
                </tr>
              </thead>
              <tbody>
                {categorias.map((cat) => (
                  <tr key={cat}>
                    <th scope="row" className="sticky left-0 z-10 bg-surface px-3 py-1 text-left font-normal">{cat}</th>
                    {rodeo.map((r) => <td key={r.mes} className={td}>{r.categorias[cat] ? formatNumero(r.categorias[cat], { max: 0 }) : <span className="text-ink-muted">—</span>}</td>)}
                  </tr>
                ))}
                <tr className="font-medium">
                  <th scope="row" className="sticky left-0 z-10 border-t border-border bg-surface px-3 py-1 text-left">Vientres</th>
                  {rodeo.map((r) => <td key={r.mes} className={`${td} border-t border-border`}>{formatNumero(r.vientres, { max: 0 })}</td>)}
                </tr>
                <tr className="font-semibold">
                  <th scope="row" className="sticky left-0 z-10 bg-surface-sunken px-3 py-1 text-left">Total</th>
                  {rodeo.map((r) => <td key={r.mes} className={`${td} bg-surface-sunken`}>{formatNumero(r.total, { max: 0 })}</td>)}
                </tr>
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
