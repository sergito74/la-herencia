import { CotizacionesPanel } from "@/components/finanzas/CotizacionesPanel";

export const metadata = {
  title: "Cotizaciones (Dólar BNA / INMAG) — La Herencia",
};

export default function CotizacionesPage() {
  return <main className="mx-auto max-w-none px-4 py-2"><CotizacionesPanel /></main>;
}

