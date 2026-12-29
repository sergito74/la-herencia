"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import Link from "next/link";

import { ResumenesListado } from "@/components/tarjetas-resumenes/ResumenesListado";
import { TarjetasSubNav } from "@/components/tarjetas/TarjetasSubNav";
import { SoloLectura } from "@/components/auth/SoloLectura";

export default function ResumenesPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader pestanas={<TarjetasSubNav />} titulo="Resúmenes de tarjeta" volver="/finanzas/tarjetas">
        <SoloLectura>
          <Link href="/finanzas/tarjetas/resumenes/nuevo" className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm hover:opacity-90">
            + Nuevo resumen
          </Link>
        </SoloLectura>
      </PageHeader>
      <div className="mt-1">
        <ResumenesListado />
      </div>
    </main>
  );
}
