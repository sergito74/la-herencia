import { CuentaSocio } from "@/components/cuentas-socios/CuentaSocio";

export const metadata = {
  title: "Cuenta corriente del socio",
};

export default function CuentaSocioPage({ params }: { params: { idSocio: string } }) {
  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <CuentaSocio idSocio={Number(params.idSocio)} />
    </main>
  );
}
