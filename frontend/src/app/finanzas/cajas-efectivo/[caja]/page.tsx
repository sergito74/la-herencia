import { PageHeader } from "@/components/ui/PageHeader";
import { notFound } from "next/navigation";

import { CajaEfectivo } from "@/components/cajas-efectivo/CajaEfectivo";
import type { CajaSlug } from "@/services/cajasEfectivoApi";
import { CajasNav } from "@/components/cajas-efectivo/CajasNav";
import { Suspense } from "react";

const CAJAS_VALIDAS: CajaSlug[] = ["giamigli-sa", "campo-chica", "condominio-lsc", "giamigli-dolares"];

const TITULOS: Record<CajaSlug, string> = {
  "giamigli-sa": "Caja Giamigli SA",
  "giamigli-dolares": "Caja Giamigli US$",
  "campo-chica": "Caja chica del campo",
  "condominio-lsc": "Condominio LSC — Movimientos vinculados",
};

export const metadata = {
  title: "Caja de efectivo",
};

export default function CajaEfectivoPage({ params }: { params: { caja: string } }) {
  const { caja } = params;
  if (!CAJAS_VALIDAS.includes(caja as CajaSlug)) {
    notFound();
  }

  return (
    <main className="mx-auto max-w-none px-6 py-3">
      <PageHeader titulo={TITULOS[caja as CajaSlug]} volver="/finanzas/cajas"
        ayuda={caja === "condominio-lsc" ? "Relaciones documentadas con Giamigli; la administración del Condominio sigue en su propio sistema." : "Pagos, cobros, aportes y retiros de socios, traspasos y arqueos. Un movimiento mal cargado se anula y se vuelve a cargar con «Corregir»."} />
      <CajasNav />
      <div className="mt-2">
        <Suspense><CajaEfectivo key={caja} caja={caja as CajaSlug} /></Suspense>
      </div>
    </main>
  );
}
