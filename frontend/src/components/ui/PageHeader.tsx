"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

/**
 * Encabezado compacto de pantalla (plantilla minimalista 29/12/2026): una sola línea de 36px con volver (flecha),
 * título, ayuda "?" en tooltip, pestañas en la misma fila, estado y acciones a la derecha (una primaria + menú ⋯).
 * Prohibido en las pantallas: h1 propio, párrafos explicativos bajo el título, "Volver a…" en fila aparte.
 */
export function PageHeader({ titulo, volver, onVolver, ayuda, pestanas, estado, mas, children }: {
  titulo: React.ReactNode;
  /** Pestañas de la sección en la misma fila del título, nunca en una fila propia. */
  pestanas?: React.ReactNode;
  /** Chips de estado (ej. "Estudio al día") al lado de las pestañas. */
  estado?: React.ReactNode;
  volver?: string;
  /** Volver a la pantalla anterior conservando su búsqueda (router.back). */
  onVolver?: () => void;
  ayuda?: string;
  /** Acciones secundarias (exportar, PDF, imprimir…) que van al menú ⋯. */
  mas?: MenuItem[];
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-2 flex min-h-[2.25rem] flex-wrap items-center gap-x-2.5 gap-y-1">
      {onVolver && !volver && (
        <button type="button" onClick={onVolver} aria-label="Volver" title="Volver" className={VOLVER}>←</button>
      )}
      {volver && (
        <Link href={volver} aria-label="Volver" title="Volver" className={VOLVER}>←</Link>
      )}
      <h1 className="truncate text-[15px] font-semibold leading-tight">{titulo}</h1>
      {ayuda && <Ayuda texto={ayuda} />}
      {pestanas && <div className="ml-1 min-w-0 max-w-full overflow-x-auto">{pestanas}</div>}
      {estado}
      {(children || (mas && mas.length > 0)) && (
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          {children}
          {mas && mas.length > 0 && <MenuMas items={mas} />}
        </div>
      )}
    </header>
  );
}

const VOLVER = "flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-ink-secondary hover:bg-surface-sunken hover:text-ink-primary";

/** Ícono "?" con la explicación al pasar el mouse (reemplaza los párrafos de ayuda). */
export function Ayuda({ texto }: { texto: React.ReactNode }) {
  const t = typeof texto === "string" ? texto : undefined;
  return (
    <span tabIndex={0} title={t} aria-label={t ?? "Ayuda"}
      className="group relative flex h-[18px] w-[18px] shrink-0 cursor-help items-center justify-center rounded-full border border-border text-[10px] font-medium text-ink-secondary hover:border-ink-muted">
      ?
      {!t && (
        <span role="tooltip" className="pointer-events-none absolute left-0 top-full z-30 mt-1 hidden w-72 rounded-md border border-border bg-surface p-2 text-left text-xs font-normal text-ink-secondary shadow-lg group-hover:block group-focus:block">
          {texto}
        </span>
      )}
    </span>
  );
}

export type MenuItem = { label: string; onClick?: () => void; href?: string; peligro?: boolean; disabled?: boolean };

/** Menú ⋯ de acciones secundarias (Polaris "More actions"). */
export function MenuMas({ items, etiqueta = "Más acciones" }: { items: MenuItem[]; etiqueta?: string }) {
  const [abierto, setAbierto] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierto) return;
    const cerrar = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setAbierto(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setAbierto(false); };
    document.addEventListener("mousedown", cerrar);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", cerrar); document.removeEventListener("keydown", esc); };
  }, [abierto]);
  const cls = (i: MenuItem) => `block w-full px-3 py-1.5 text-left text-sm disabled:opacity-50 ${i.peligro ? "text-status-danger hover:bg-status-danger-bg" : "text-ink-primary hover:bg-surface-sunken"}`;
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-label={etiqueta} title={etiqueta} aria-expanded={abierto} onClick={() => setAbierto((v) => !v)}
        className="flex h-8 w-8 items-center justify-center rounded-md border border-border bg-surface text-ink-secondary hover:bg-surface-sunken hover:text-ink-primary">
        ⋯
      </button>
      {abierto && (
        <div role="menu" className="absolute right-0 top-full z-40 mt-1 min-w-[12rem] rounded-md border border-border bg-surface py-1 shadow-lg">
          {items.map((i) => i.href ? (
            <a key={i.label} role="menuitem" href={i.href} target={i.href.startsWith("/api") ? "_blank" : undefined} rel="noreferrer"
              onClick={() => setAbierto(false)} className={cls(i)}>{i.label}</a>
          ) : (
            <button key={i.label} role="menuitem" type="button" disabled={i.disabled}
              onClick={() => { setAbierto(false); i.onClick?.(); }} className={cls(i)}>{i.label}</button>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Barra fija de guardado al pie de los formularios (Shopify "contextual save bar"): estado a la izquierda,
 * Cancelar/Guardar a la derecha, siempre visible. Ctrl+S dispara onGuardar.
 */
export function BarraGuardar({ onGuardar, onCancelar, cancelarHref, guardando, deshabilitado, textoGuardar = "Guardar",
  estado, children }: {
  onGuardar?: () => void;
  onCancelar?: () => void;
  cancelarHref?: string;
  guardando?: boolean;
  deshabilitado?: boolean;
  textoGuardar?: string;
  /** Texto de estado a la izquierda (ej. error resumido). */
  estado?: React.ReactNode;
  /** Botones extra a la derecha, antes de Cancelar. */
  children?: React.ReactNode;
}) {
  useEffect(() => {
    if (!onGuardar) return;
    const h = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (!guardando && !deshabilitado) onGuardar();
      }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onGuardar, guardando, deshabilitado]);
  const sec = "inline-flex h-8 items-center rounded-md border border-border bg-surface px-3 text-sm font-medium text-ink-primary hover:bg-surface-sunken";
  return (
    <div className="sticky bottom-0 z-20 -mx-4 mt-3 flex min-h-[3rem] shrink-0 items-center gap-2 border-t border-border bg-surface/95 px-4 py-2 backdrop-blur print:hidden"
      style={{ paddingBottom: "max(0.5rem, env(safe-area-inset-bottom))" }}>
      <div className="min-w-0 flex-1 truncate text-xs text-ink-secondary">{estado}</div>
      {children}
      {cancelarHref ? <Link href={cancelarHref} className={sec}>Cancelar</Link>
        : onCancelar ? <button type="button" onClick={onCancelar} className={sec}>Cancelar</button> : null}
      {onGuardar && (
        <button type="button" onClick={onGuardar} disabled={guardando || deshabilitado}
          title="Guardar (Ctrl+S)"
          className="inline-flex h-8 items-center gap-2 rounded-md bg-accion px-3.5 text-sm font-medium text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60">
          {guardando ? "Guardando…" : textoGuardar}
          <kbd className="hidden rounded border border-white/30 px-1 text-[10px] font-sans sm:inline">Ctrl S</kbd>
        </button>
      )}
    </div>
  );
}
