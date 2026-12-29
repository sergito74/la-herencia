"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Suspense, useState } from "react";

import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";
import { ConciliacionFlujo } from "@/components/ganaderia/ConciliacionFlujo";
import { CuadroResultado } from "@/components/ganaderia/CuadroResultado";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import {
  fetchResultadoGanadero,
  recalcularResultadoGanadero,
  type MonedaGanaderia,
  type VistaGanaderia,
} from "@/services/ganaderiaApi";

function anioActual(vista: VistaGanaderia): number {
  const hoy = new Date();
  const mes = hoy.getMonth() + 1;
  return mes >= (vista === "ejercicio" ? 4 : 7) ? hoy.getFullYear() : hoy.getFullYear() - 1;
}

const etiqueta = (a: number) => `${a}/${String(a + 1).slice(-2)}`;

/** 052 US1 + FR-023: resultado ganadero por ejercicio/campaña y conciliación con el flujo de caja (reparto aproximado). */
export default function ResultadoGanaderoPage() {
  const [seccion, setSeccion] = useState<"resultado" | "conciliacion">("resultado");
  const [vista, setVista] = useState<VistaGanaderia>("ejercicio");
  const [moneda, setMoneda] = useState<MonedaGanaderia>("USD");
  const [cantidad, setCantidad] = useState<"5" | "10">("5");
  const [campo, setCampo] = useState<"todos" | "1" | "2">("todos");
  const establecimiento = campo === "todos" ? undefined : Number(campo);
  const hasta = anioActual(vista);
  const desde = hasta - Number(cantidad) + 1;
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["ganaderia", "resultado", vista, moneda, desde, hasta, campo],
    queryFn: () => fetchResultadoGanadero(vista, moneda, etiqueta(desde), etiqueta(hasta), establecimiento),
    staleTime: 5 * 60_000,
    enabled: seccion === "resultado",
  });
  const recalcular = useMutation({
    mutationFn: recalcularResultadoGanadero,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ganaderia", "resultado"] });
      qc.invalidateQueries({ queryKey: ["ganaderia", "conciliacion-flujo"] });
    },
  });

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Resultado ganadero"
        ayuda="Ventas de hacienda, pastaje y costos imputados a la ganadería (sanidad, alimentación, forrajes y silo, personal), con el margen bruto, la estructura, el resultado operativo y la conciliación aproximada con el flujo de caja."
        pestanas={
          <Segmentos size="sm" etiqueta="Sección" valor={seccion} onChange={setSeccion}
            opciones={[
              { id: "resultado", label: "Resultado" },
              { id: "conciliacion", label: "Conciliación con el flujo" },
            ]} />
        }>
        <button type="button" onClick={() => recalcular.mutate()} disabled={recalcular.isPending}
          className="rounded-md border border-border px-2.5 py-1 text-sm hover:bg-surface-sunken disabled:opacity-50">
          {recalcular.isPending ? "Recalculando…" : "Recalcular"}
        </button>
      </PageHeader>
      <Suspense><NuevosParaRevisar modulo="ganaderia" /></Suspense>
      {seccion === "conciliacion" ? (
        <ConciliacionFlujo />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <Segmentos size="sm" etiqueta="Período" valor={vista} onChange={setVista}
              opciones={[{ id: "ejercicio", label: "Ejercicio (abr–mar)" }, { id: "campania", label: "Campaña (jul–jun)" }]} />
            <Segmentos size="sm" etiqueta="Moneda" valor={moneda} onChange={setMoneda}
              opciones={[{ id: "USD", label: "us$" }, { id: "ARS", label: "$" }]} />
            <Segmentos size="sm" etiqueta="Cantidad de períodos" valor={cantidad} onChange={setCantidad}
              opciones={[{ id: "5", label: "Últimos 5" }, { id: "10", label: "Últimos 10" }]} />
            <Segmentos size="sm" etiqueta="Campo" valor={campo} onChange={setCampo}
              opciones={[{ id: "todos", label: "Todos los campos" }, { id: "1", label: "La Herencia" }, { id: "2", label: "San Pedro" }]} />
            {q.data?.conversion && <span className="text-xs text-ink-muted">Dólar: {q.data.conversion}</span>}
          </div>
          {vista === "campania" && (
            <NotaLinea className="mb-2">{"Por campaña el resultado es un margen de caja: no incluye la variación del stock de hacienda."}</NotaLinea>
          )}
          {q.isLoading ? <LoadingState rows={12} />
            : q.isError ? <ErrorState message="No se pudo calcular el resultado ganadero." onRetry={() => q.refetch()} />
            : !q.data || !q.data.filas.length ? <EmptyState message="No hay ventas ni costos ganaderos en estos períodos." />
            : (
              <>
                {q.data.nota && <p className="mb-2 text-sm text-ink-secondary">{q.data.nota}</p>}
                <CuadroResultado datos={q.data} vista={vista} establecimiento={establecimiento} />
                {vista === "ejercicio" && (
                  <p className="mt-2 text-xs text-ink-muted">
                    Diferencia de inventario estimada: stock propio al 31/03 (recuento más cercano) × kg × precio de mercado
                    (INMAG del día × coeficiente de la categoría según nuestras ventas; toro = 500 kg de novillo) menos el % de
                    gastos de venta del ejercicio. Abrí cada renglón para ver el cálculo por categoría.
                    {q.data.avisos.length > 0 && " Los ejercicios sin recuento cercano no tienen inventario."}
                  </p>
                )}
              </>
            )}
        </>
      )}
    </main>
  );
}
