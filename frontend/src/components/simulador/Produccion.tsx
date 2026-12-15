"use client";

import { formatNumero } from "@/lib/format";
import type { ParametroSim } from "@/services/simuladorApi";

/** Producción supuesta (solo lectura): hectáreas y rinde por cultivo, y rodeo por campaña. */
export function Produccion({ parametros }: { parametros: ParametroSim[] }) {
  const campanias = [...new Set(parametros.filter((p) => p.campania).map((p) => p.campania))].sort();
  const valor = (clave: string, ambito: string, c: string) => parametros.find((p) => p.clave === clave && p.ambito === ambito && p.campania === c)?.valor ?? null;
  const cultivos = [...new Map(parametros.filter((p) => p.clave === "agri.ha").map((p) => [p.ambito, p.ambitoTexto])).entries()];
  const nombreCultivo = (texto: string) => texto.split(" · ")[1] ?? texto;
  const porCultivo = [...new Set(cultivos.map(([, t]) => nombreCultivo(t)))].sort();
  const celda = (v: number | null, max = 1) => (v === null ? "—" : formatNumero(v, { max }));
  const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
  const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";

  return (
    <div className="space-y-6">
      <section>
        <h2 className="mb-2 text-sm font-semibold">Agricultura</h2>
        <div className="overflow-auto rounded border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-sunken">
              <tr>
                <th scope="col" className="border-b border-border px-3 py-2 text-left font-medium">Lote y cultivo</th>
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
        <h2 className="mb-2 text-sm font-semibold">Hacienda</h2>
        <div className="overflow-auto rounded border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-sunken">
              <tr>
                <th scope="col" className="border-b border-border px-3 py-2 text-left font-medium">Rodeo</th>
                {campanias.map((c) => <th key={c} scope="col" className={th}>{c}</th>)}
              </tr>
            </thead>
            <tbody>
              {[
                ["Vientres", (c: string) => valor("gan.vientres", "", c)],
                ["Cabezas totales", (c: string) => valor("gan.cabezas", "", c)],
                ["Terneros destetados", (c: string) => {
                  const v = valor("gan.vientres", "", c), p = valor("gan.prenez", "", c), d = valor("gan.destete", "", c);
                  return v !== null && p !== null && d !== null ? (v * p * d) / 10000 : null;
                }],
              ].map(([nombre, f]) => (
                <tr key={nombre as string} className="border-b border-border last:border-0">
                  <th scope="row" className="px-3 py-1 text-left font-normal">{nombre as string}</th>
                  {campanias.map((c) => <td key={c} className={td}>{celda((f as (c: string) => number | null)(c), 0)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
