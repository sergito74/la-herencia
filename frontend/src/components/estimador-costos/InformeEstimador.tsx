"use client";

import { formatNumero } from "@/lib/format";
import type { Informe } from "@/services/estimadorCostosApi";

const usd = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `us$ ${formatNumero(v, { min: 2, max: 2 })}`);
const ha = (v: number | null | undefined) => (v === null || v === undefined ? "—" : formatNumero(v, { min: 2, max: 2 }));

const COLOR_ESTADO: Record<string, string> = {
  cumplida: "bg-emerald-100 text-emerald-800", parcial: "bg-amber-100 text-amber-800", pendiente: "bg-sky-100 text-sky-800",
  condicional: "bg-violet-100 text-violet-800", omitida: "bg-slate-100 text-slate-600", revisar: "bg-red-100 text-red-800", no_realizada: "bg-slate-100 text-slate-600", no_aplica: "bg-slate-100 text-slate-600",
};

/** Informe profesional del estimador (054): se usa en la pestaña propia y en la pantalla de producción. */
export function InformeEstimador({ informe }: { informe: Informe }) {
  const e = informe.encabezado;
  const r = informe.resumen;
  return (
    <article className="mx-auto max-w-[210mm] bg-white p-4 text-[13px] text-slate-800 shadow print:p-0 print:shadow-none">
      <header className="mb-3 rounded-md bg-emerald-800 px-4 py-2 text-white print:mb-5 print:px-5 print:py-4">
        <p className="text-xs uppercase tracking-wider opacity-80">{e.establecimiento}</p>
        <h2 className="text-sm font-semibold print:text-xl">{e.titulo} — {e.cultivo} {e.campania}</h2>
        <p className="mt-1 text-xs opacity-90">
          Foto al {e.fechaCorte} · {ha(e.superficie)} ha {e.baseSuperficie}
          {e.cotizacion ? ` · Dólar BNA $ ${formatNumero(e.cotizacion, { min: 2, max: 2 })} (${e.fechaCotizacion})` : ""} · Emitido {e.emitido}
        </p>
        {!e.asegurable && <p className="mt-1 text-xs font-semibold">Cultivo que no se asegura: estimación para flujo de caja.</p>}
      </header>

      <section className="mb-3 print:mb-6 grid grid-cols-4 gap-3">
        <div className="rounded-md border-2 border-emerald-700 p-3">
          <p className="text-xs text-slate-500">Costo total de implantación</p>
          <p className="text-lg font-bold">{usd(r.total)}</p>
          <p className="text-xs">{usd(r.totalHa)} / ha</p>
        </div>
        {r.bloques.map((b) => (
          <div key={b.codigo} className="rounded-md border border-slate-300 p-3">
            <p className="text-xs text-slate-500">{b.codigo}. {b.nombre}</p>
            <p className="text-base font-semibold">{usd(b.dolares)}</p>
            <p className="text-xs">{usd(b.dolaresHa)} / ha</p>
          </div>
        ))}
      </section>

      <h2 className="mb-2 border-b border-emerald-700 pb-1 font-semibold text-emerald-900">Avance contra la plantilla del cultivo</h2>
      <table className="mb-3 print:mb-6 w-full border-collapse text-xs">
        <thead><tr className="bg-slate-100 text-left">
          <th className="p-1">Etapa</th><th className="p-1">Momento</th><th className="p-1">Tipo</th><th className="p-1">Estado</th>
          <th className="p-1 text-right">Ha hechas</th><th className="p-1 text-right">Ha faltan</th><th className="p-1">Evidencia</th>
        </tr></thead>
        <tbody>{informe.avance.map((a) => (
          <tr key={a.codigo} className="border-b border-slate-200 align-top">
            <td className="p-1 font-medium">{a.etapa}</td><td className="p-1">{a.momento}</td><td className="p-1">{a.tipo}</td>
            <td className="p-1"><span className={`rounded px-1.5 py-0.5 ${COLOR_ESTADO[a.estado] ?? ""}`}>{a.estadoTexto}</span></td>
            <td className="p-1 text-right">{ha(a.haHechas)}</td><td className="p-1 text-right">{ha(a.haFaltantes)}</td>
            <td className="p-1">{a.evidencia}{a.disparador ? ` · ${a.disparador}` : ""}</td>
          </tr>))}
        </tbody>
      </table>

      {informe.fueraDePlantilla.length > 0 && (<>
        <h3 className="mb-1 text-xs font-semibold">Trabajos fuera de la plantilla (su costo ya está en lo hecho)</h3>
        <ul className="mb-3 print:mb-6 list-disc pl-5 text-xs">{informe.fueraDePlantilla.map((f) => (
          <li key={f.orden}>Orden {f.orden} del {f.fecha}: {f.labor}, {ha(f.superficie)} ha, {usd(f.costo)}</li>))}</ul>
      </>)}

      <h2 className="mb-2 border-b border-emerald-700 pb-1 font-semibold text-emerald-900">Detalle de costos</h2>
      <TablaCostos filas={informe.costos} />
      {informe.informativos.length > 0 && (<>
        <h3 className="mb-1 mt-3 text-xs font-semibold">Informativo (no suma al costo de implantación)</h3>
        <TablaCostos filas={informe.informativos} />
      </>)}

      <h2 className="mb-2 mt-3 print:mt-6 border-b border-emerald-700 pb-1 font-semibold text-emerald-900">Pendiente estimado</h2>
      <table className="mb-3 print:mb-6 w-full border-collapse text-xs">
        <thead><tr className="bg-slate-100 text-left">
          <th className="p-1">Etapa</th><th className="p-1 text-right">Ha</th><th className="p-1 text-right">us$/ha</th><th className="p-1 text-right">us$</th><th className="p-1">Cómo se estimó</th>
        </tr></thead>
        <tbody>{informe.pendiente.map((p, i) => (
          <tr key={i} className={`border-b border-slate-200 align-top ${p.suma ? "" : "text-slate-400"}`}>
            <td className="p-1 font-medium">{p.etapa}</td><td className="p-1 text-right">{ha(p.superficie)}</td>
            <td className="p-1 text-right">{ha(p.dolaresHa)}</td><td className="whitespace-nowrap p-1 text-right">{usd(p.dolares)}</td><td className="p-1">{p.origen}</td>
          </tr>))}
        </tbody>
      </table>

      {informe.notas.length > 0 && (
        <footer className="border-t border-slate-300 pt-2 text-[11px] text-slate-500">
          {informe.notas.map((n, i) => <p key={i}>{n}</p>)}
        </footer>
      )}
    </article>
  );
}

function TablaCostos({ filas }: { filas: Informe["costos"] }) {
  return (
    <table className="w-full border-collapse text-xs">
      <thead><tr className="bg-slate-100 text-left">
        <th className="p-1">Bloque</th><th className="p-1">Rubro</th><th className="p-1">Concepto</th><th className="p-1 text-right">Ha</th>
        <th className="p-1 text-right">us$</th><th className="p-1 text-right">us$/ha</th><th className="p-1">Origen</th>
      </tr></thead>
      <tbody>{filas.map((c, i) => (
        <tr key={i} className="border-b border-slate-200 align-top">
          <td className="p-1">{c.bloque}</td><td className="p-1">{c.rubro}</td><td className="p-1">{c.descripcion}</td>
          <td className="p-1 text-right">{ha(c.superficie)}</td><td className="whitespace-nowrap p-1 text-right">{usd(c.dolares)}</td>
          <td className="p-1 text-right">{ha(c.dolaresHa)}</td><td className="p-1">{c.origen}</td>
        </tr>))}
      </tbody>
    </table>
  );
}
