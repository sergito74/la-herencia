import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";

/** Botón del sistema (design/agroux-frontend-redesign.md, regla 18/11/2026):
 * - primary: la acción principal de la pantalla, grafito (paleta B 29/12/2026, una por zona);
 * - secondary: acciones comunes, con borde;
 * - ghost: acciones de bajo peso dentro de tablas o tarjetas;
 * - danger: acciones que borran o anulan.
 * Los acentos agro/ganadería son solo para etiquetas, no para botones. */
export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md";

const BASE = "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md font-medium transition-colors " +
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-agro/40 disabled:cursor-not-allowed disabled:opacity-60";
const VARIANTES: Record<ButtonVariant, string> = {
  primary: "bg-accion text-white hover:bg-accion-hover",
  secondary: "border border-border bg-surface text-ink-primary hover:bg-surface-sunken",
  ghost: "text-agro hover:bg-agro-light",
  danger: "border border-status-danger/40 bg-surface text-status-danger hover:bg-status-danger-bg",
};
const TAMANIOS: Record<ButtonSize, string> = { sm: "h-7 px-2.5 text-xs", md: "h-8 px-3 text-sm" };

export function buttonClass(variant: ButtonVariant = "secondary", size: ButtonSize = "md", extra = ""): string {
  return `${BASE} ${VARIANTES[variant]} ${TAMANIOS[size]} ${extra}`.trim();
}

export function Button({ variant = "secondary", size = "md", className = "", type = "button", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; size?: ButtonSize }) {
  return <button type={type} className={buttonClass(variant, size, className)} {...rest} />;
}

export function ButtonLink({ href, variant = "secondary", size = "md", className = "", children }:
  { href: string; variant?: ButtonVariant; size?: ButtonSize; className?: string; children: ReactNode }) {
  return <Link href={href} className={buttonClass(variant, size, className)}>{children}</Link>;
}
