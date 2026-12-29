"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";

import { FormularioRetiroDocumento } from "@/components/ordenes/FormularioRetiroDocumento";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { fetchOrden, urlExportarFormularioRetiro, urlPdfFormularioRetiro } from "@/services/ordenesApi";

/** Formulario de Retiro listo para imprimir o guardar como PDF (A4 apaisado). */
function Contenido() {
  const id = Number(useParams<{ idOrden: string }>().idOrden);
  const imprimir = useSearchParams().get("imprimir") === "1";
  const { data: orden, isLoading, isError } = useQuery({ queryKey: ["orden", id], queryFn: () => fetchOrden(id), staleTime: 0 });

  useEffect(() => {
    if (imprimir && orden?.formularioRetiro) {
      const t = setTimeout(() => window.print(), 300);
      return () => clearTimeout(t);
    }
  }, [imprimir, orden]);

  if (isLoading) return <LoadingState />;
  if (isError || !orden) return <ErrorState message="No se pudo cargar la orden." />;
  if (!orden.formularioRetiro) return <p className="text-sm text-ink-secondary">La orden {id} no tiene Formulario de Retiro.</p>;
  return (
    <>
      <div className="print:hidden">
        <PageHeader titulo={`Formulario de retiro · Orden N° ${id}`} volver={`/produccion/ordenes/${id}`}>
          <button type="button" onClick={() => window.print()} className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm hover:opacity-90">
            Imprimir
          </button>
          <a href={urlPdfFormularioRetiro(id)} className="rounded border border-border px-3 py-1.5 text-sm hover:bg-surface-sunken">
            Exportar a PDF
          </a>
          <a href={urlExportarFormularioRetiro(id)} className="rounded border border-border px-3 py-1.5 text-sm hover:bg-surface-sunken">
            Exportar a Excel
          </a>
        </PageHeader>
      </div>
      <div className="rounded border border-border print:border-0 print:shadow-none">
        <FormularioRetiroDocumento orden={orden} />
      </div>
    </>
  );
}

export default function FormularioRetiroPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2 print:p-0">
      <style>{"@page { size: A4 landscape; margin: 10mm; }"}</style>
      <Suspense fallback={null}>
        <Contenido />
      </Suspense>
    </main>
  );
}
