import { ConciliacionHistorica } from "@/components/conciliacion-historico/ConciliacionHistorica";
import { EncabezadoCuenta } from "@/components/cajas-efectivo/EncabezadoCuenta";
import { PestanasCuentas } from "@/components/cuentas-corrientes/CuentaCorriente";

export const metadata = {
  title: "Conciliación histórica",
};

export default function ConciliacionHistoricaPage() {
  return (
    <main className="mx-auto max-w-none px-6 py-2">
      <EncabezadoCuenta titulo="Conciliación histórica de cuentas corrientes" acento="caja" pestanas={<PestanasCuentas activa="historico" />}
        ayuda="Resultado de aplicar retroactivamente el histórico de pagos y cobros (2015-2026) contra compras y ventas: qué quedó exacto, qué se aplicó con mejor esfuerzo y qué necesita revisión manual (solo lectura)." />
      <ConciliacionHistorica />
    </main>
  );
}
