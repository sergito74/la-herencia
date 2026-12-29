"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { RemitosSubNav } from "@/components/remitos/RemitosSubNav";
import { VinculosPropuestosListado } from "@/components/remitos/VinculosPropuestosListado";

export default function Page() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Vínculos remito ↔ factura propuestos" volver="/produccion/remitos" pestanas={<RemitosSubNav grupo="remitos" />} />
      <div>
        <VinculosPropuestosListado />
      </div>
    </main>
  );
}
