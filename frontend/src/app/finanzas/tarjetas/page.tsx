"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { TarjetasSaldos } from "@/components/tarjetas-cuenta/TarjetasSaldos";
import { TarjetasListado } from "@/components/tarjetas/TarjetasListado";
import { TarjetasSubNav } from "@/components/tarjetas/TarjetasSubNav";

export default function TarjetasPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader pestanas={<TarjetasSubNav />} titulo="Tarjetas" />
      <div className="mt-1">
        <TarjetasSaldos />
      </div>
      <div className="mt-1">
        <TarjetasListado />
      </div>
    </main>
  );
}
