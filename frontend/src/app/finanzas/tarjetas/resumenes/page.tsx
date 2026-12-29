"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import Link from "next/link";

import { ResumenesListado } from "@/components/tarjetas-resumenes/ResumenesListado";
import { TarjetasSubNav } from "@/components/tarjetas/TarjetasSubNav";
import { SoloLectura } from "@/components/auth/SoloLectura";

export default function ResumenesPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Resúmenes de tarjeta" volver="/finanzas/tarjetas">
        <SoloLectura>
          <Link href="/finanzas/tarjetas/resumenes/nuevo" className="rounded-md bg-accion font-medium text-white transition-colors hover:bg-accion-hover disabled:opacity-60 px-3 py-1 text-sm hover:opacity-90">
            + Nuevo resumen
          </Link>
        </SoloLectura>
      </PageHeader>
      <div>
        <TarjetasSubNav />
      </div>
      <div className="mt-3">
        <ResumenesListado />
      </div>
    </main>
  );
}
