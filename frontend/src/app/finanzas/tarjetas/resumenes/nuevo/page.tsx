import { ResumenForm } from "@/components/tarjetas-resumenes/ResumenForm";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata = {
  title: "Nuevo resumen de tarjeta",
};

export default function NuevoResumenPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Nuevo resumen de tarjeta" volver="/finanzas/tarjetas/resumenes" />
      <div className="mt-2">
        <ResumenForm mode="alta" />
      </div>
    </main>
  );
}
