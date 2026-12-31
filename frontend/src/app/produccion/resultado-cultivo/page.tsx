"use client";

import { useState } from "react";

import { SelectorCultivoCampania } from "@/components/resultado-cultivo/FormularioAccess";
import { FormularioResultados } from "@/components/resultado-cultivo/FormularioResultados";
import { ResumenCampaniaResultados } from "@/components/resultado-cultivo/ResumenCampaniaResultados";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";

/** Resultado de cultivo: formato y cálculos del formulario FrmResultados de Access. Sin cultivo elegido muestra el resumen
 * de la campaña (31/12/2026, Sergio: reemplaza «Toda la campaña», que no tenía uso operativo). */
export default function ResultadoCultivoPage() {
  // 31/12/2026 (Sergio): lo realizado solo, o más la estimación de lo pendiente.
  const [alcance, setAlcance] = useState<"proyectado" | "realizado">("proyectado");
  const [idCultivo, setIdCultivo] = useState<number | null>(null);
  const [idCampania, setIdCampania] = useState<number | null>(null);
  const listo = idCultivo !== null && idCampania !== null;

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Resultado de cultivo" ayuda="Igual que el formulario Resultados de Access: superficies, rindes, costos directos, ventas, deducciones, margen bruto y rentabilidad, en pesos y dólares.">
        <Segmentos etiqueta="Resultado" size="sm" valor={alcance} onChange={setAlcance}
          opciones={[{ id: "proyectado", label: "Proyectado" }, { id: "realizado", label: "Realizado" }]} />
      </PageHeader>
      <p className="mb-2 text-xs text-ink-secondary">
        {alcance === "proyectado"
          ? "Lo realizado más la estimación de lo pendiente (cosecha sin facturar, grano sin liquidar): resultado esperado cuando esté todo facturado y liquidado."
          : "Solo lo facturado y liquidado, sin estimaciones."}
      </p>

      <div className="space-y-3">
        <SelectorCultivoCampania idCultivo={idCultivo} idCampania={idCampania} onCultivo={setIdCultivo} onCampania={setIdCampania} />
        {listo ? (
          <>
            <button type="button" className="text-xs font-medium text-finance hover:underline" onClick={() => setIdCultivo(null)}>← Todos los cultivos de la campaña</button>
            <FormularioResultados idCultivo={idCultivo} idCampania={idCampania} alcance={alcance} />
          </>
        ) : (
          <ResumenCampaniaResultados idCampania={idCampania} proyectado={alcance === "proyectado"}
            onCampania={(id) => { setIdCultivo(null); setIdCampania(id); }}
            onCultivo={(c, k) => { setIdCultivo(c); setIdCampania(k); }} />
        )}
      </div>
    </main>
  );
}
