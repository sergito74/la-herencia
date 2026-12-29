import { VentaHaciendaForm } from "@/components/ventas-hacienda/VentaHaciendaForm";
import { PageHeader } from "@/components/ui/PageHeader";

export const metadata = {
  title: "Nueva venta de hacienda",
};

export default function NuevaVentaHaciendaPage() {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Nueva venta de hacienda" volver="/ventas/hacienda" />
      <div>
        <VentaHaciendaForm mode="alta" />
      </div>
    </main>
  );
}
