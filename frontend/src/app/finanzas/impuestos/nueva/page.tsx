import { PageHeader } from "@/components/ui/PageHeader";
import { ImpuestoForm } from "@/components/impuestos/ImpuestoForm";

export const metadata = {
  title: "Nueva boleta de impuesto",
};

export default function NuevaBoletaPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Nueva boleta de impuesto" volver="/finanzas/impuestos" />
      <ImpuestoForm />
    </main>
  );
}
