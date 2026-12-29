"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Segmentos } from "@/components/ui/Segmentos";

import { PagosRemuneracionListado } from "@/components/remuneraciones/PagosRemuneracionListado";
import { RemuneracionesListado } from "@/components/remuneraciones/RemuneracionesListado";

const TABS = ["Liquidaciones", "Pagos"] as const;

export default function RemuneracionesPage() {
  const searchParams = useSearchParams();
  const [tab, setTab] = useState<(typeof TABS)[number]>("Liquidaciones");
  const highlight = searchParams.get("highlight");
  const highlightKey = highlight ? Number(highlight) : undefined;
  const empleadoInicial = searchParams.get("empleado");

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Remuneraciones"
        pestanas={<Segmentos size="sm" etiqueta="Secciones" opciones={TABS.map((t) => ({ id: t, label: t }))} valor={tab} onChange={setTab} />} />

      <div className="mt-3">
        {tab === "Liquidaciones" ? (
          <RemuneracionesListado highlightKey={highlightKey} empleadoInicial={empleadoInicial} />
        ) : (
          <PagosRemuneracionListado />
        )}
      </div>
    </main>
  );
}
