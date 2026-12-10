"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { InformeEstimador } from "@/components/estimador-costos/InformeEstimador";
import { fetchInforme, urlAseguradora, urlDescarga, type ParametrosInforme } from "@/services/estimadorCostosApi";

function parametros(sp: URLSearchParams): ParametrosInforme {
  const n = (k: string) => (sp.get(k) ? Number(sp.get(k)) : undefined);
  return {
    idFoto: n("idFoto"), idCultivo: n("idCultivo"), idCampania: n("idCampania"),
    fechaCorte: sp.get("fechaCorte") ?? undefined,
    incluirCondicionales: sp.get("incluirCondicionales") === "false" ? false : undefined,
  };
}

function Contenido() {
  const p = parametros(useSearchParams());
  const q = useQuery({ queryKey: ["estimador", "informe", p], queryFn: () => fetchInforme(p) });
  return (
    <main className="min-h-screen bg-slate-200 py-6 print:bg-white print:py-0">
      <div className="mx-auto mb-3 flex max-w-[210mm] justify-end gap-2 print:hidden">
        <a href={urlDescarga("pdf", p)} className="rounded bg-emerald-700 px-3 py-1.5 text-sm text-white hover:bg-emerald-800">Descargar PDF</a>
        <a href={urlDescarga("xlsx", p)} className="rounded border border-emerald-700 bg-white px-3 py-1.5 text-sm text-emerald-800 hover:bg-emerald-50">Descargar Excel</a>
        <a href={urlAseguradora(p)} className="rounded border border-emerald-700 bg-white px-3 py-1.5 text-sm text-emerald-800 hover:bg-emerald-50">Versión para aseguradora</a>
      </div>
      {q.isLoading && <p className="text-center text-sm">Armando el informe…</p>}
      {q.isError && <p className="text-center text-sm text-red-700">{(q.error as Error).message}</p>}
      {q.data && <InformeEstimador informe={q.data} />}
    </main>
  );
}

/** Informe del estimador en su propia pestaña, sin menú, listo para imprimir o descargar. */
export default function InformeEstimadorPage() {
  return <Suspense><Contenido /></Suspense>;
}
