"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { buttonClass } from "@/components/ui/Button";
import { PageHeader } from "@/components/ui/PageHeader";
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
    <main className="min-h-screen bg-surface-sunken px-4 py-2 print:bg-surface print:p-0">
      <div className="mx-auto max-w-[210mm] print:hidden">
        <PageHeader
          titulo="Informe de costo de implantación"
          mas={[
            { label: "Descargar Excel", href: urlDescarga("xlsx", p) },
            { label: "Versión para aseguradora", href: urlAseguradora(p) },
          ]}
        >
          <a href={urlDescarga("pdf", p)} className={buttonClass("primary")}>Descargar PDF</a>
        </PageHeader>
      </div>
      {q.isLoading && <p className="text-center text-sm">Armando el informe…</p>}
      {q.isError && <p className="text-center text-sm text-status-danger">{(q.error as Error).message}</p>}
      {q.data && <InformeEstimador informe={q.data} />}
    </main>
  );
}

/** Informe del estimador en su propia pestaña, sin menú, listo para imprimir o descargar. */
export default function InformeEstimadorPage() {
  return <Suspense><Contenido /></Suspense>;
}
