import { PageHeader } from "@/components/ui/PageHeader";
import Link from "next/link";
import { Suspense } from "react";

import { VentasGranosListado } from "@/components/ventas-granos/VentasGranosListado";
import { LoadingState } from "@/components/ui/States";
import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";
import { SoloLectura } from "@/components/auth/SoloLectura";

export const metadata = {
  title: "Ventas de granos",
};

export default function VentasGranosPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <Suspense fallback={null}>
        <NuevosParaRevisar modulo="granos" />
      </Suspense>
      <PageHeader titulo="Ventas de granos">
        <SoloLectura>
          <Link
            href="/ventas/granos/nueva"
            className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm hover:opacity-90"
          >
            + Nueva venta de granos
          </Link>
        </SoloLectura>
      </PageHeader>
      <div>
        <Suspense fallback={<LoadingState />}>
          <VentasGranosListado />
        </Suspense>
      </div>
    </main>
  );
}
