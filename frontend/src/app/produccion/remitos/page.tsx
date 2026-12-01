"use client";

import { Suspense } from "react";

import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemitosListado } from "@/components/remitos/RemitosListado";
import { RemitosSubNav } from "@/components/remitos/RemitosSubNav";

export default function RemitosPage() {
  return (
    <main className="mx-auto max-w-none px-6 py-3">
      <PageHeader titulo="Remitos" pestanas={<RemitosSubNav grupo="remitos" />} />
      <Suspense fallback={null}>
        <NuevosParaRevisar modulo="remitos" />
      </Suspense>
      <div>
        <RemitosListado />
      </div>
    </main>
  );
}
