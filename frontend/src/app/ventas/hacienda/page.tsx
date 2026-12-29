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
            className="rounded-md bg-accion font-medium text-white transition-colors hover:bg-accion-hover disabled:opacity-60 px-3 py-1 text-sm hover:opacity-90"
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
