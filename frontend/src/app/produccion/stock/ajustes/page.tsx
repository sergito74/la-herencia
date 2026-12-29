"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { AjustesListado } from "@/components/stock/AjustesListado";
import { RemitosSubNav } from "@/components/remitos/RemitosSubNav";

export default function Page() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Ajustes de inventario" volver="/produccion/stock" pestanas={<RemitosSubNav grupo="existencias" />} />
      <div>
        <AjustesListado />
      </div>
    </main>
  );
}
