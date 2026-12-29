"use client";

import { Suspense } from "react";

import { RemitoForm } from "@/components/remitos/RemitoForm";
import { PageHeader } from "@/components/ui/PageHeader";

export default function NuevoRemitoPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Nuevo remito" volver="/produccion/remitos" />
      <div>
        <Suspense fallback={null}>
          <RemitoForm />
        </Suspense>
      </div>
    </main>
  );
}
