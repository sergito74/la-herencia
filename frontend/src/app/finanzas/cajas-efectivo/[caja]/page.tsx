import { notFound } from "next/navigation";

import { CajaEfectivo } from "@/components/cajas-efectivo/CajaEfectivo";
import type { CajaSlug } from "@/services/cajasEfectivoApi";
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

  const ayuda = caja === "condominio-lsc"
    ? "Solo movimientos vinculados con Giamigli; la administración del Condominio sigue en su propio sistema. El neto no es el efectivo ni la deuda del Condominio (ver Cuenta)."
    : "Pagos, cobros, aportes y retiros de socios, traspasos y arqueos. Un movimiento mal cargado se anula y se vuelve a cargar con «Corregir».";
  return (
    <main className="mx-auto max-w-none px-6 py-2">
      <Suspense><CajaEfectivo key={caja} caja={caja as CajaSlug} titulo={TITULOS[caja as CajaSlug]} ayuda={ayuda} /></Suspense>
    </main>
  );
}
