"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAuth } from "@/components/auth/AuthContext";
import { esPantallaMovil, pantallasDelRol, useVersionMovil } from "@/lib/versionMovil";

/** En el celular solo se muestran las pantallas optimizadas: el inicio es una lista de accesos y
 *  el resto de las pantallas muestran un aviso con la opción de pasar a la versión completa. */
export function GuardiaMovil({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { usuario } = useAuth();
  const { movil, setCompleta } = useVersionMovil();
  const pantallas = pantallasDelRol(usuario?.rol);

  if (!movil || !usuario || pathname === "/login" || esPantallaMovil(pathname, pantallas)) return <>{children}</>;

  const inicio = pathname === "/";
  return (
    <main className="mx-auto max-w-md space-y-3 px-3 py-4">
      {inicio ? (
        <h1 className="px-1 text-lg font-semibold text-ink-primary">¿Qué vas a hacer?</h1>
      ) : (
        <div className="rounded-lg border border-border bg-surface p-3 text-sm text-ink-secondary">
          Esta pantalla no está disponible en la versión para celular.
        </div>
      )}
      <nav className="space-y-2">
        {pantallas.map((p) => (
          <Link
            key={p.href}
            href={p.href}
            className="block rounded-xl border border-border bg-surface px-4 py-3 shadow-sm active:bg-surface-sunken"
          >
            <span className="block text-base font-semibold text-ink-primary">{p.label}</span>
            <span className="block text-sm text-ink-secondary">{p.descripcion}</span>
          </Link>
        ))}
      </nav>
      {!inicio && (
        <button
          type="button"
          onClick={() => setCompleta(true)}
          className="min-h-[44px] w-full rounded-md border border-border px-3 text-sm text-ink-secondary"
        >
          Abrir igual en la versión completa
        </button>
      )}
    </main>
  );
}
