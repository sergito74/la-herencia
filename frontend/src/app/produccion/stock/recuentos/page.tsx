"use client";

import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { PageHeader } from "@/components/ui/PageHeader";
import { RemitosSubNav } from "@/components/remitos/RemitosSubNav";
import { RecuentoUpload } from "@/components/stock/RecuentoUpload";
import { RecuentosListado } from "@/components/stock/RecuentosListado";

/** 28/12/2026: Recuentos con pantalla propia (antes estaban abajo de Ajustes de inventario). */
export default function Page() {
  const qc = useQueryClient();
  const [subir, setSubir] = useState(false);

  function refrescar() {
    qc.invalidateQueries({ queryKey: ["recuentos"] });
    qc.invalidateQueries({ queryKey: ["ajustes"] });
    qc.invalidateQueries({ queryKey: ["existencias"] });
  }

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader
        titulo="Recuentos de insumos"
        volver="/produccion/stock"
        pestanas={<RemitosSubNav grupo="existencias" />}
      >
          <div className="flex gap-2">
            <button type="button" onClick={() => setSubir(true)} className="rounded-md border border-border h-8 px-3 inline-flex items-center text-sm text-ink-primary hover:bg-surface-sunken">
              Subir planilla
            </button>
            <Link href="/produccion/stock/recuento" className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm">
              + Nuevo recuento
            </Link>
          </div>
      </PageHeader>
      <RecuentosListado onAnulado={refrescar} />
      <RecuentoUpload abierto={subir} onClose={() => setSubir(false)} onAplicado={refrescar} />
    </main>
  );
}
