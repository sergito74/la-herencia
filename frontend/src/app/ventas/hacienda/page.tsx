"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import Link from "next/link";

import { VentasHaciendaListado } from "@/components/ventas-hacienda/VentasHaciendaListado";
import { Suspense } from "react";
import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";
import { SoloLectura } from "@/components/auth/SoloLectura";

export default function VentasHaciendaPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <Suspense fallback={null}>
        <NuevosParaRevisar modulo="ventas" />
      </Suspense>
      <PageHeader titulo="Ventas de hacienda">
        <SoloLectura>
          <Link
            href="/ventas/hacienda/nueva"
            className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm hover:opacity-90"
          >
            + Nueva venta de hacienda
          </Link>
        </SoloLectura>
      </PageHeader>
      <div>
        <VentasHaciendaListado />
      </div>
    </main>
  );
}
