import { PageHeader } from "@/components/ui/PageHeader";
import Link from "next/link";
import { Suspense } from "react";

import { ComprasListado } from "@/components/compras/ComprasListado";
import { LoadingState } from "@/components/ui/States";
import { ComprasConRevision } from "@/components/documentos-nuevos/ComprasConRevision";
import { SoloLectura } from "@/components/auth/SoloLectura";

export const metadata = {
  title: "Compras",
};

export default function ComprasPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Compras">
        <SoloLectura>
          <Link
            href="/compras/nueva"
            className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm hover:opacity-90"
          >
            + Nueva compra
          </Link>
        </SoloLectura>
      </PageHeader>
      <div>
        <Suspense fallback={<LoadingState />}>
          <ComprasConRevision listado={<ComprasListado />} />
        </Suspense>
      </div>
    </main>
  );
}
