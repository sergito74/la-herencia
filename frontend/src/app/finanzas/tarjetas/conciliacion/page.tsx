"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { BandejaConciliacion } from "@/components/tarjetas-conciliacion/BandejaConciliacion";
import { TarjetasSubNav } from "@/components/tarjetas/TarjetasSubNav";

export default function ConciliacionPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader pestanas={<TarjetasSubNav />} titulo="Conciliación de consumos" volver="/finanzas/tarjetas" />
      <div className="mt-1">
        <BandejaConciliacion />
      </div>
    </main>
  );
}
