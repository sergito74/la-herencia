import { CajasResumen } from "@/components/cajas-efectivo/CajasResumen";

export const metadata = { title: "Cajas y socios" };

export default function CajasPage() {
  return (
    <main className="mx-auto max-w-none px-6 py-2">
      <CajasResumen />
    </main>
  );
}
