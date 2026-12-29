"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";

import { RemitoForm } from "@/components/remitos/RemitoForm";
import { PageHeader } from "@/components/ui/PageHeader";

export default function EditarRemitoPage() {
  const params = useParams<{ idRemito: string }>();
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo={`Editar remito ${params.idRemito}`} volver={`/produccion/remitos/${params.idRemito}`} />
      <div>
        <Suspense fallback={null}>
          <RemitoForm idRemito={Number(params.idRemito)} />
        </Suspense>
      </div>
    </main>
  );
}
