"use client";

import { useParams } from "next/navigation";

import { RemitoDetalleView } from "@/components/remitos/RemitoDetalleView";

export default function RemitoDetallePage() {
  const params = useParams<{ idRemito: string }>();
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <RemitoDetalleView idRemito={Number(params.idRemito)} />
    </main>
  );
}
