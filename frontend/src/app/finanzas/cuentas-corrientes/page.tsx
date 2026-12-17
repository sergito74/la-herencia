import { CuentaCorriente } from "@/components/cuentas-corrientes/CuentaCorriente";
import { Suspense } from "react";
import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";

export const metadata = {
  title: "Cuentas corrientes",
};

export default function CuentasCorrientesPage() {
  return (
    <main className="mx-auto max-w-none px-6 py-2">
      <Suspense fallback={null}>
        <NuevosParaRevisar modulo="cuentas_corrientes" />
      </Suspense>
      <Suspense fallback={null}>
        <CuentaCorriente />
      </Suspense>
    </main>
  );
}
