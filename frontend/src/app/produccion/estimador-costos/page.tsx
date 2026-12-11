"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { InformeEstimador } from "@/components/estimador-costos/InformeEstimador";
import { PageHeader } from "@/components/ui/PageHeader";
import { formatFecha, formatNumero } from "@/lib/format";
import {
  borrarFoto, fetchCampanias, fetchCultivos, fetchFotos, fetchInforme, guardarFoto, urlAseguradora, urlInforme,
} from "@/services/estimadorCostosApi";

const hoy = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

/** Estimador de costo de implantación (054): foto a una fecha de lo hecho, lo hecho sin valuar y lo pendiente. */
export default function EstimadorCostosPage() {
  const qc = useQueryClient();
  const [idCultivo, setIdCultivo] = useState<number | null>(null);
  const [idCampania, setIdCampania] = useState<number | null>(null);
  const [fechaCorte, setFechaCorte] = useState(hoy());
  const [incluirCondicionales, setIncluirCondicionales] = useState(true);
  const [comentario, setComentario] = useState("");

  const cultivos = useQuery({ queryKey: ["estimador", "cultivos"], queryFn: fetchCultivos });
  const campanias = useQuery({ queryKey: ["estimador", "campanias", idCultivo], queryFn: () => fetchCampanias(idCultivo!), enabled: idCultivo !== null });
  useEffect(() => {
    if (campanias.data?.length === 1 && idCampania === null) setIdCampania(campanias.data[0].idCampania);
  }, [campanias.data, idCampania]);
  const listo = idCultivo !== null && idCampania !== null;
  const params = { idCultivo: idCultivo ?? undefined, idCampania: idCampania ?? undefined, fechaCorte, incluirCondicionales };
  const informe = useQuery({ queryKey: ["estimador", "informe", params], queryFn: () => fetchInforme(params), enabled: listo });
  const fotos = useQuery({ queryKey: ["estimador", "fotos", idCultivo, idCampania], queryFn: () => fetchFotos(idCultivo!, idCampania!), enabled: listo });

  const guardar = useMutation({
    mutationFn: () => guardarFoto({ idCultivo: idCultivo!, idCampania: idCampania!, fechaCorte, incluirCondicionales, comentario: comentario || undefined }),
    onSuccess: () => { setComentario(""); qc.invalidateQueries({ queryKey: ["estimador", "fotos"] }); },
  });
  const borrar = useMutation({ mutationFn: borrarFoto, onSuccess: () => qc.invalidateQueries({ queryKey: ["estimador", "fotos"] }) });

  return (
    <main className="mx-auto max-w-none px-6 py-3">
      <PageHeader titulo="Estimador de costo de implantación" ayuda="Solo cultivos en curso (campaña vigente, sin cosechar). Foto a una fecha: lo hecho y valuado, lo hecho sin factura y lo que falta, estimado con las campañas anteriores. En dólares, para pedir la cotización del seguro." />
      <div className="mb-4 flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col">Cultivo
          <select className="rounded border border-border px-2 py-1" value={idCultivo ?? ""} onChange={(e) => { setIdCultivo(e.target.value ? Number(e.target.value) : null); setIdCampania(null); }}>
            <option value="">Elegir…</option>
            {cultivos.data?.map((c) => <option key={c.idCultivo} value={c.idCultivo}>{c.cultivo}{c.asegurable ? "" : " (no se asegura)"}</option>)}
          </select>
        </label>
        <label className="flex flex-col">Campaña
          <select className="rounded border border-border px-2 py-1" value={idCampania ?? ""} disabled={!idCultivo} onChange={(e) => setIdCampania(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Elegir…</option>
            {campanias.data?.map((c) => <option key={c.idCampania} value={c.idCampania}>{c.campania}</option>)}
          </select>
        </label>
        <label className="flex flex-col">Fecha de la foto
          <input type="date" className="rounded border border-border px-2 py-1" value={fechaCorte} max={hoy()} onChange={(e) => setFechaCorte(e.target.value)} />
        </label>
        <label className="flex items-center gap-2 pb-1">
          <input type="checkbox" checked={incluirCondicionales} onChange={(e) => setIncluirCondicionales(e.target.checked)} />
          Sumar aplicaciones que dependen del año
        </label>
        {listo && (
          <a href={urlInforme(params)} target="_blank" rel="noopener noreferrer" className="rounded bg-emerald-700 px-3 py-1.5 text-white hover:bg-emerald-800">
            Ver informe en pestaña nueva
          </a>
        )}
        {listo && (
          <a href={urlAseguradora(params)} className="rounded border border-emerald-700 px-3 py-1.5 text-emerald-800 hover:bg-emerald-50">
            Versión para aseguradora (PDF)
          </a>
        )}
      </div>

      {listo && (
        <section className="mb-4 rounded border border-border p-3 text-sm">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="font-semibold">Fotos guardadas</span>
            <input className="min-w-64 flex-1 rounded border border-border px-2 py-1" placeholder="Comentario (opcional), ej.: enviada a la aseguradora" value={comentario} onChange={(e) => setComentario(e.target.value)} />
            <button type="button" className="rounded bg-emerald-700 px-3 py-1 text-white disabled:opacity-50" disabled={guardar.isPending || !informe.data} onClick={() => guardar.mutate()}>
              Guardar esta foto
            </button>
          </div>
          {fotos.data?.length ? (
            <ul className="space-y-1">{fotos.data.map((f) => (
              <li key={f.idFoto} className="flex flex-wrap items-center gap-3">
                <span>Foto al {formatFecha(f.fechaCorte)}: us$ {formatNumero(f.total, { min: 2, max: 2 })}</span>
                <span className="text-muted">{f.usuario ?? ""} · {formatFecha(f.fechaGuardado)}{f.comentario ? ` · ${f.comentario}` : ""}</span>
                <a className="text-emerald-800 underline" href={urlInforme({ idFoto: f.idFoto })} target="_blank" rel="noopener noreferrer">Abrir informe</a>
                <button type="button" className="text-red-700 underline" onClick={() => { if (confirm("¿Borrar esta foto guardada?")) borrar.mutate(f.idFoto); }}>Borrar</button>
              </li>))}</ul>
          ) : <p className="text-muted">Todavía no hay fotos guardadas de este cultivo y campaña.</p>}
        </section>
      )}

      {informe.isLoading && <p className="text-sm">Calculando (la primera vez tarda unos segundos)…</p>}
      {informe.isError && <p className="text-sm text-red-700">{(informe.error as Error).message}</p>}
      {informe.data && <div className="bg-slate-100 py-4"><InformeEstimador informe={informe.data} /></div>}
    </main>
  );
}
