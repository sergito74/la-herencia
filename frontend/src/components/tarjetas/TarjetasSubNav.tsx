"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/finanzas/tarjetas", label: "Tarjetas" },
  { href: "/finanzas/tarjetas/resumenes", label: "Resúmenes" },
  { href: "/finanzas/tarjetas/compras-en-cuotas", label: "Compras en cuotas" },
  { href: "/finanzas/tarjetas/conciliacion", label: "Conciliación" },
  { href: "/finanzas/tarjetas/control", label: "Control" },
] as const;

/** Sub-navegación entre las secciones del módulo Tarjetas — antes solo
 * existía un link de nav global al catálogo, sin ningún camino visible
 * hacia Resúmenes ni Compras en cuotas (feedback 2026-09-21: "no hay un
 * link o botón que permita cargar un nuevo resumen" — el botón existía,
 * nadie podía llegar a la pantalla). */
export function TarjetasSubNav() {
  const pathname = usePathname();

  return (
    <nav aria-label="Secciones" className="inline-flex flex-wrap gap-0.5 rounded-lg border border-border bg-surface-sunken/70 p-0.5">
      {TABS.map((t) => {
        const activo = t.href === "/finanzas/tarjetas" ? pathname === t.href : pathname?.startsWith(t.href);
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={activo ? "page" : undefined}
            className={`rounded-md px-2 py-0.5 text-[13px] font-medium transition-colors ${
              activo ? "bg-surface text-ink-primary ring-1 ring-border" : "text-ink-secondary hover:bg-surface/70 hover:text-ink-primary"
            }`}
          >
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
