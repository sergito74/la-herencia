"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ConsolidadoCampaniaView } from "@/components/resultado-cultivo/ConsolidadoCampaniaView";
import { SelectorCultivoCampania } from "@/components/resultado-cultivo/FormularioAccess";
import { FormularioResultados } from "@/components/resultado-cultivo/FormularioResultados";
import { SelectorCampania } from "@/components/resultado-cultivo/SelectorCampania";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { fetchCampanias, fetchResultadoCampania } from "@/services/resultadoCultivoApi";

/** Resultado de cultivo: formato y cálculos del formulario FrmResultados de Access; "Toda la campaña" conserva el consolidado. */
export default function ResultadoCultivoPage() {
  const [vista, setVista] = useState<"cultivo" | "campania">("cultivo");
  // 31/12/2026 (Sergio): lo realizado solo, o más la estimación de lo pendiente, en las dos vistas.
  const [alcance, setAlcance] = useState<"proyectado" | "realizado">("proyectado");
  const [idCultivo, setIdCultivo] = useState<number | null>(null);
  const [idCampania, setIdCampania] = useState<number | null>(null);
  const [campaniaConsolidado, setCampaniaConsolidado] = useState<number | null>(null);
  const campanias = useQuery({ queryKey: ["resultado-cultivo", "campanias"], queryFn: fetchCampanias, enabled: vista === "campania" });
  const idCons = campaniaConsolidado ?? campanias.data?.campaniaActualId ?? null;
  const consolidado = useQuery({
    queryKey: ["resultado-cultivo", "campania", idCons, alcance], queryFn: () => fetchResultadoCampania(idCons!, alcance === "proyectado"),
    enabled: vista === "campania" && idCons !== null,
  });

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Resultado de cultivo" ayuda="Igual que el formulario Resultados de Access: superficies, rindes, costos directos, ventas, deducciones, margen bruto y rentabilidad, en pesos y dólares.">
        <Segmentos etiqueta="Vista" size="sm" valor={vista} onChange={setVista}
          opciones={[{ id: "cultivo", label: "Por cultivo" }, { id: "campania", label: "Toda la campaña" }]} />
        <Segmentos etiqueta="Resultado" size="sm" valor={alcance} onChange={setAlcance}
          opciones={[{ id: "proyectado", label: "Proyectado" }, { id: "realizado", label: "Realizado" }]} />
      </PageHeader>
      <p className="mb-2 text-xs text-ink-secondary">
        {alcance === "proyectado"
          ? "Lo realizado más la estimación de lo pendiente (cosecha sin facturar, grano sin liquidar): resultado esperado cuando esté todo facturado y liquidado."
          : "Solo lo facturado y liquidado, sin estimaciones."}
      </p>

      {vista === "cultivo" ? (
        <div className="space-y-3">
          <SelectorCultivoCampania idCultivo={idCultivo} idCampania={idCampania} onCultivo={setIdCultivo} onCampania={setIdCampania} />
          {idCultivo !== null && idCampania !== null
            ? <FormularioResultados idCultivo={idCultivo} idCampania={idCampania} alcance={alcance} />
            : <p className="text-sm text-ink-secondary">Elegí cultivo y campaña.</p>}
        </div>
      ) : (
        <div className="space-y-3">
          <SelectorCampania campanias={campanias.data?.campanias ?? []} seleccionada={idCons} cargando={campanias.isPending} onChange={setCampaniaConsolidado} />
          <ConsolidadoCampaniaView datos={consolidado.data} cargando={campanias.isPending || consolidado.isPending}
            error={campanias.isError || consolidado.isError}
            onReintentar={() => (campanias.isError ? campanias.refetch() : consolidado.refetch())} idCultivoSeleccionado={null} proyectado={alcance === "proyectado"} />
        </div>
      )}
    </main>
  );
}
