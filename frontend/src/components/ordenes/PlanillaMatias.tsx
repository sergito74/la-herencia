"use client";
import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Button } from "@/components/ui/Button";
import { Callout } from "@/components/ui/Callout";
import { formatCantidad, formatFecha } from "@/lib/format";
import { fetchPlanillaMatias, leerPlanillaMatias, resolverAvisoMatias, urlFotoMatias, type LecturaPlanillaMatias } from "@/services/ordenesApi";

const CULTIVO: Record<string, string> = {
  G: "Girasol", GR: "Girasol", T: "Trigo", S1: "Soja 1ª", S2: "Soja 2ª", M: "Maíz", M1: "Maíz", MZDIF: "Maíz diferido",
  AV: "Avena", PAST: "Pastura",
};
const MOMENTO: [RegExp, string][] = [
  [/^PREM/, "preemergencia"], [/^POST/, "post-emergencia"], [/^FUNGI/, "fungicida"], [/^RESID/, "residual"],
  [/^GRAMI/, "graminicida"], [/^INSECT/, "insecticida"], [/^BCHO/, "barbecho"],
];

/** "G Post" → "Girasol · post-emergencia"; "MzDif prem" → "Maíz diferido · preemergencia". */
export function momentoLegible(m: string): string {
  const s = m.trim().toUpperCase().replace(/\s+/g, " ");
  const k = Object.keys(CULTIVO).sort((a, b) => b.length - a.length).find(c => s.replace(/ /g, "").startsWith(c));
  if (!k) return m;
  const resto = s.replace(/ /g, "").slice(k.length);
  const tipo = MOMENTO.find(([re]) => re.test(resto));
  const nro = resto.match(/(\d+)$/)?.[1];
  return `${CULTIVO[k]}${tipo ? ` · ${tipo[1]}${nro ? ` ${nro}` : ""}` : ""}`;
}

function Momentos({ lista }: { lista?: string[] }) {
  return <div className="flex flex-wrap gap-1.5">{(lista ?? []).map(m => <span key={m} className="rounded-sm bg-agro-light px-2 py-0.5 text-xs font-medium text-agro">{momentoLegible(m)}</span>)}</div>;
}

function Tarjeta({ fecha, estado, tono, momentos, children }: { fecha: string; estado: string; tono: "success" | "warning" | "danger" | "neutral"; momentos?: string[]; children?: React.ReactNode }) {
  const borde = { success: "border-l-status-success", warning: "border-l-status-warning", danger: "border-l-status-danger", neutral: "border-l-border-strong" }[tono];
  return <article className={`rounded-md border border-border border-l-4 ${borde} bg-surface p-4`}>
    <header className="flex flex-wrap items-center justify-between gap-2">
      <div className="space-y-1.5">
        <h3 className="text-sm font-semibold text-ink-primary">Orden de pulverización del {formatFecha(fecha)}</h3>
        <Momentos lista={momentos} />
      </div>
      <StatusBadge label={estado} tone={tono} />
    </header>
    {children && <div className="mt-3 text-sm text-ink-secondary">{children}</div>}
  </article>;
}

/** 18/11/2026: órdenes de pulverización de Matías. Desde 30/12/2026 se leen de las fotos que manda por WhatsApp
 * (carpeta "Ordenes fumigaciones"), a pedido. Las nuevas se crean Planificadas con los productos del stock elegidos por FIFO. */
function Fotos({ fotos }: { fotos?: string[] }) {
  if (!fotos?.length) return null;
  return <p className="mt-2 flex flex-wrap gap-x-3">{fotos.map((f, n) => <a key={f} href={urlFotoMatias(f)} target="_blank" rel="noreferrer"
    className="text-finance underline">{fotos.length === 1 ? "Ver la foto" : `Ver la foto ${n + 1}`}</a>)}</p>;
}

/** Botón de la barra de la página: lee las fotos y deja el resultado en la franja (que solo aparece si hay algo). */
export function LeerOrdenesMatias() {
  const qc = useQueryClient();
  const [ocupado, setOcupado] = useState(false);
  const [nota, setNota] = useState("");

  async function leer() {
    setOcupado(true); setNota("");
    try {
      const r = await leerPlanillaMatias();
      qc.setQueryData<LecturaPlanillaMatias>(["planilla-matias"], r);
      await qc.invalidateQueries({ queryKey: ["ordenes"] });
      await qc.invalidateQueries({ queryKey: ["inicio"] });
      if (!r.creadas?.length && !r.paraRevisar?.length && !r.cambiadas?.length) {
        setNota("Sin órdenes nuevas");
        setTimeout(() => setNota(""), 5000);
      }
    } catch (e) { setNota(e instanceof Error ? e.message : "No se pudieron leer las fotos"); }
    finally { setOcupado(false); }
  }
  return <SoloLectura><span className="inline-flex items-center gap-2">
    {nota && <span className="text-sm text-ink-secondary">{nota}</span>}
    <button type="button" disabled={ocupado} onClick={leer}
      className="rounded border border-border px-3 py-1.5 text-sm hover:bg-surface-sunken disabled:opacity-60">{ocupado ? "Leyendo…" : "Leer las órdenes"}</button>
  </span></SoloLectura>;
}

export function PlanillaMatias() {
  const qc = useQueryClient();
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");
  const { data } = useQuery({ queryKey: ["planilla-matias"], queryFn: fetchPlanillaMatias });

  async function resuelta(fecha: string) {
    setOcupado(true); setError("");
    try { qc.setQueryData<LecturaPlanillaMatias>(["planilla-matias"], await resolverAvisoMatias(fecha)); await qc.invalidateQueries({ queryKey: ["inicio"] }); }
    catch (e) { setError(e instanceof Error ? e.message : "No se pudo marcar como resuelta"); }
    finally { setOcupado(false); }
  }
  const BotonResuelta = ({ fecha }: { fecha: string }) => <SoloLectura><Button size="sm" variant="secondary" className="mt-3" disabled={ocupado}
    onClick={() => resuelta(fecha)}>Ya está resuelta</Button></SoloLectura>;

  const creadas = data?.creadas ?? [], revisar = data?.paraRevisar ?? [], cambiadas = data?.cambiadas ?? [];

  const tono = revisar.length ? "error" : creadas.some(c => c.faltantes.length) || cambiadas.length ? "aviso" : "info";
  const resumen = revisar.length
    ? `${revisar.length === 1 ? "1 orden" : `${revisar.length} órdenes`} para revisar`
    : creadas.length ? `${creadas.length === 1 ? "1 orden cargada" : `${creadas.length} órdenes cargadas`}${creadas.some(c => c.faltantes.length) ? " · falta stock" : ""}`
    : "";
  const hayDetalle = creadas.length > 0 || revisar.length > 0 || cambiadas.length > 0;
  if (!hayDetalle) return null;
  return <Callout tono={tono} titulo="Órdenes de Matías"
    resumen={`${resumen}${data?.leida ? ` · última lectura ${formatFecha(data.leida)} ${data.leida.slice(11, 16)} h` : ""}${error ? ` · ${error}` : ""}`}>
    {hayDetalle ? <div className="grid gap-3 lg:grid-cols-2">
      {creadas.map(c => <Tarjeta key={c.fecha} fecha={c.fecha} momentos={c.momentos} estado={c.faltantes.length ? "Cargada · falta stock" : "Cargada"} tono={c.faltantes.length ? "warning" : "success"}>
        {c.idOrden && <p>Quedó como <Link className="font-medium text-finance underline" href={`/produccion/ordenes/${c.idOrden}/editar`}>orden {c.idOrden}</Link>, planificada.</p>}
        {c.faltantes.length > 0 && <div className="mt-2">
          <p className="font-medium text-status-warning">Hay que comprar antes de aplicar:</p>
          <ul className="mt-1 space-y-0.5">{c.faltantes.map(f => <li key={f.producto} className="flex justify-between gap-4 border-b border-border/60 py-0.5 last:border-0">
            <span>{f.producto}</span><span className="font-data tabular-nums">{formatCantidad(f.falta)} {f.unidad?.toLowerCase() ?? ""}</span></li>)}</ul>
        </div>}
      </Tarjeta>)}
      {revisar.map(r => <Tarjeta key={r.fecha} fecha={r.fecha} momentos={r.momentos} estado="Para revisar" tono="danger">
        <p className="mb-2">No se cargó: la orden tiene datos que no cierran o que no se pudieron leer en la foto. Si Matías manda la foto corregida, guardala en la carpeta y volvé a leer.</p>
        <ul className="space-y-1.5">{r.problemas.map(p => <li key={p} className="flex gap-2"><span aria-hidden className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-status-danger" /><span>{p}</span></li>)}</ul>
        <Fotos fotos={r.fotos} />
        <BotonResuelta fecha={r.fecha} />
      </Tarjeta>)}
      {cambiadas.map(c => <Tarjeta key={c.fecha} fecha={c.fecha} estado="Llegó otra foto" tono="neutral">
        {c.idOrden ? <p>Llegó una foto distinta de esta orden después de cargarla como <Link className="font-medium text-finance underline" href={`/produccion/ordenes/${c.idOrden}/editar`}>orden {c.idOrden}</Link>. Revisá si hay que ajustarla.</p>
          : <p>Llegó una foto distinta de esta orden después de que la diste por resuelta. Revisá si hay que ajustar la orden.</p>}
        <Fotos fotos={c.fotos} />
        <BotonResuelta fecha={c.fecha} />
      </Tarjeta>)}
    </div> : null}
  </Callout>;
}
