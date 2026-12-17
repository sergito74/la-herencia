import { SaldosListado } from "@/components/cuentas-corrientes/SaldosListado";

export const metadata = {
  title: "Saldos de cuentas corrientes",
};

export default function SaldosCuentasCorrientesPage() {
  return (
    <main className="mx-auto max-w-none px-6 py-2">
      <SaldosListado />
    </main>
  );
}
