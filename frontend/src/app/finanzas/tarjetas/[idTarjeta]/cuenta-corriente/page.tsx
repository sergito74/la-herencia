"use client";

import { useParams } from "next/navigation";

import { TarjetaCuentaTabla } from "@/components/tarjetas-cuenta/TarjetaCuentaTabla";

export default function TarjetaCuentaCorrientePage() {
  const params = useParams<{ idTarjeta: string }>();
  return (
    <main className="mx-auto max-w-none px-6 py-3">
      <TarjetaCuentaTabla idTarjeta={Number(params.idTarjeta)} />
    </main>
  );
}
