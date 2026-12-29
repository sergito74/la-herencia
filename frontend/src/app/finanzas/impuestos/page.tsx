"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { ImpuestosListado } from "@/components/impuestos/ImpuestosListado";
import { RetencionesListado } from "@/components/impuestos/RetencionesListado";
import { RetencionesVentaHaciendaListado } from "@/components/ventas-hacienda/RetencionesVentaHaciendaListado";
import { RetencionesIVAGranosListado } from "@/components/ventas-granos/RetencionesIVAGranosListado";
import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";

const TABS = ["Impuestos", "Retenciones", "Retenciones Venta Hacienda", "Retenciones IVA Granos"] as const;

export default function ImpuestosPage() {
  const searchParams = useSearchParams();
  const tabParam = searchParams.get("tab");
  const [tab, setTab] = useState<(typeof TABS)[number]>(
    tabParam === "retenciones-venta-hacienda"
      ? "Retenciones Venta Hacienda"
      : tabParam === "retenciones-iva-granos"
        ? "Retenciones IVA Granos"
      : tabParam === "retenciones"
        ? "Retenciones"
        : "Impuestos"
  );
  const highlight = searchParams.get("highlight");
  const highlightKey = highlight ? Number(highlight) : undefined;

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <Suspense fallback={null}>
        <NuevosParaRevisar modulo="impuestos" />
      </Suspense>
      <PageHeader titulo="Impuestos" ayuda="Boletas de impuestos (alta, edición y baja) y retenciones impositivas (solo lectura)."
        pestanas={<Segmentos size="sm" etiqueta="Secciones" opciones={TABS.map((t) => ({ id: t, label: t }))} valor={tab} onChange={setTab} />} />

      <div className="mt-3">
        {tab === "Impuestos" && <ImpuestosListado highlightKey={highlightKey} />}
        {tab === "Retenciones" && <RetencionesListado highlightKey={highlightKey} />}
        {tab === "Retenciones IVA Granos" && <RetencionesIVAGranosListado />}
        {tab === "Retenciones Venta Hacienda" && (
          <RetencionesVentaHaciendaListado highlightKey={highlightKey} />
        )}
      </div>
    </main>
  );
}
