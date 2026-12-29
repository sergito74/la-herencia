"use client";

import { esMontoNegativo } from "@/lib/format";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { ACENTO, type Acento } from "@/lib/acentos";

/** Encabezado común de las 8 vistas de Cajas y socios (17/12/2026, diseño de los agentes de frontend):
 * franja 1 = volver + navegación (la pestaña activa es el título), franja 2 = saldos + estado + acciones sobre
 * fondo de acento, franja 3 = filtros en una línea. */

export type SaldoTile = { etiqueta: string; valor: React.ReactNode; principal?: boolean; nota?: string; cargando?: boolean };
export type AccionMenu = { label: string; onClick: () => void; deshabilitada?: boolean };
export type EstadoCuenta = { tono: "ok" | "pendiente"; texto: string; detalle?: React.ReactNode; onClick?: () => void };

const NAV = [
  { grupo: "Cajas", acento: "caja" as Acento, items: [
    { href: "/finanzas/cajas-efectivo/giamigli-sa", label: "Giamigli SA" },
    { href: "/finanzas/cajas-efectivo/giamigli-dolares", label: "Giamigli US$" },
    { href: "/finanzas/cajas-efectivo/campo-chica", label: "Caja chica" } ] },
  { grupo: "Socios", acento: "socio" as Acento, items: [
    { href: "/finanzas/cuentas-socios/1", label: "Sergio" },
    { href: "/finanzas/cuentas-socios/2", label: "Lucy" },
    { href: "/finanzas/cuentas-socios/4", label: "Ceci" } ] },
  { grupo: "Condominio", acento: "condominio" as Acento, items: [
    { href: "/finanzas/cuentas-socios/3", label: "Cuenta" },
    { href: "/finanzas/cajas-efectivo/condominio-lsc", label: "Vinculados" } ] },
];

function MasAcciones({ acciones }: { acciones: AccionMenu[] }) {
  const [abierto, setAbierto] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const fuera = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setAbierto(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setAbierto(false); };
    document.addEventListener("mousedown", fuera); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", fuera); document.removeEventListener("keydown", esc); };
  }, []);
  if (!acciones.length) return null;
  return (
    <div ref={ref} className="relative">
      <button type="button" aria-haspopup="menu" aria-expanded={abierto} onClick={() => setAbierto((v) => !v)}
        className="h-8 rounded-md border border-border bg-surface px-3 text-sm text-ink-primary hover:bg-surface-sunken">
        Más acciones ▾
      </button>
      {abierto && (
        <div role="menu" className="absolute right-0 z-30 mt-1 min-w-[14rem] rounded-md border border-border bg-surface py-1 shadow-lg">
          {acciones.map((a) => (
            <button key={a.label} role="menuitem" type="button" disabled={a.deshabilitada}
              onClick={() => { setAbierto(false); a.onClick(); }}
              className="block w-full px-3 py-1.5 text-left text-sm text-ink-primary hover:bg-surface-sunken disabled:opacity-50">
              {a.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function BadgeEstado({ estado }: { estado: EstadoCuenta }) {
  const [abierto, setAbierto] = useState(false);
  const ok = estado.tono === "ok";
  const cls = ok ? "bg-status-success-bg text-status-success" : "bg-status-warning-bg text-status-warning ring-1 ring-status-warning/40";
  return (
    <div className="relative" onMouseLeave={() => setAbierto(false)}>
      <button type="button" onMouseEnter={() => setAbierto(true)} onFocus={() => setAbierto(true)} onBlur={() => setAbierto(false)}
        onClick={estado.onClick ?? (() => setAbierto((v) => !v))}
        className={`inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-full px-3 text-xs font-medium ${cls}`}>
        <span aria-hidden>{ok ? "✓" : "●"}</span>{estado.texto}
      </button>
      {abierto && estado.detalle && (
        <div className="absolute right-0 z-30 mt-1 w-[28rem] rounded-md border border-border bg-surface p-3 text-xs text-ink-secondary shadow-lg">
          {estado.detalle}
        </div>
      )}
    </div>
  );
}

export function EncabezadoCuenta({ titulo, acento, ayuda, saldos = [], accionPrincipal, acciones = [], estados = [], aviso, filtros, filtrosDerecha, pestanas, extras }: {
  /** Solo para lectores de pantalla: el título visible es la pestaña activa. */
  titulo: string;
  acento: Acento;
  ayuda?: string;
  saldos?: SaldoTile[];
  accionPrincipal?: { label: string; onClick: () => void };
  acciones?: AccionMenu[];
  estados?: EstadoCuenta[];
  /** Panel desplegado debajo (formularios, pendientes). */
  aviso?: React.ReactNode;
  filtros?: React.ReactNode;
  filtrosDerecha?: React.ReactNode;
  /** Pestañas propias en lugar de la navegación de Cajas y socios (ej. medios de Tesorería). */
  pestanas?: React.ReactNode;
  /** Controles propios junto a las acciones (ej. botón que abre su propio panel). */
  extras?: React.ReactNode;
}) {
  const path = usePathname();
  const { usuario } = useAuth();
  const lectura = usuario?.rol === "Lectura";
  const a = ACENTO[acento];
  return (
    <header className="mb-2 space-y-2">
      <h1 className="sr-only">{titulo}</h1>
      <nav aria-label={pestanas ? titulo : "Cajas y cuentas de socios"} className="flex h-9 items-center gap-1 overflow-hidden border-b border-border text-sm">
        {pestanas ?? <>
        <Link href="/finanzas/cajas" aria-current={path === "/finanzas/cajas" ? "page" : undefined}
          className={`-mb-px mr-2 whitespace-nowrap border-b-2 px-2.5 py-1.5 ${path === "/finanzas/cajas" ? "border-current font-semibold text-ink-primary" : "border-transparent text-ink-secondary hover:text-ink-primary"}`}>Resumen</Link>
        {NAV.map((g, i) => (
          <div key={g.grupo} className={`flex items-center gap-0.5 ${i ? "ml-3 border-l border-border pl-3" : ""}`}>
            <span className="mr-1 text-[11px] font-medium uppercase tracking-wide text-ink-muted">{g.grupo}</span>
            {g.items.map((x) => {
              const activo = path === x.href;
              return (
                <Link key={x.href} href={x.href} aria-current={activo ? "page" : undefined}
                  className={`-mb-px whitespace-nowrap border-b-2 px-2.5 py-1.5 ${activo ? `${ACENTO[g.acento].texto} border-current font-semibold` : "border-transparent text-ink-secondary hover:text-ink-primary"}`}>
                  {x.label}
                </Link>
              );
            })}
          </div>
        ))}
        </>}
        {ayuda && (
          <span tabIndex={0} title={ayuda} aria-label={ayuda}
            className="ml-auto flex h-5 w-5 shrink-0 cursor-help items-center justify-center rounded-full border border-border text-[11px] text-ink-secondary">?</span>
        )}
      </nav>

      {(saldos.length > 0 || accionPrincipal || acciones.length > 0 || estados.length > 0 || extras) && <section className={`flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border border-border border-l-4 ${a.borde} ${a.fondo} px-3 py-2`}>
        <div className="flex flex-wrap items-stretch gap-2">
          {saldos.map((s) => (
            <div key={s.etiqueta} title={s.nota}
              className={`rounded-md bg-surface px-3 py-1 ring-1 ring-border ${s.principal ? "min-w-[13rem]" : "min-w-[9rem]"}`}>
              <div className="flex items-center gap-1 text-[11px] font-medium uppercase tracking-wide text-ink-secondary">
                {s.etiqueta}
                {s.nota && <span aria-label={s.nota} className={`cursor-help ${a.texto}`}>ⓘ</span>}
              </div>
              <div className={`font-data whitespace-nowrap font-semibold leading-tight ${s.principal ? "text-lg" : "text-base"} ${esMontoNegativo(s.valor) ? "text-status-danger" : s.principal ? a.texto : "text-ink-primary"}`}>
                {s.cargando ? "…" : s.valor}
              </div>
            </div>
          ))}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {estados.map((e) => <BadgeEstado key={e.texto} estado={e} />)}
          {extras}
          {!lectura && accionPrincipal && (
            <button type="button" onClick={accionPrincipal.onClick}
              className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm">
              {accionPrincipal.label}
            </button>
          )}
          <MasAcciones acciones={lectura ? acciones.filter((x) => x.label.startsWith("Ver") || x.label === "Arqueos" || x.label === "Movimientos") : acciones} />
        </div>
      </section>}

      {aviso}

      {(filtros || filtrosDerecha) && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-secondary">{filtros}</div>
          {filtrosDerecha && <div className="font-data text-xs text-ink-secondary">{filtrosDerecha}</div>}
        </div>
      )}
    </header>
  );
}

/** Pestaña con el mismo estilo que la navegación de Cajas y socios, para pestañas manejadas por estado. */
export function Pestana({ activa, acento = "caja", onClick, children }: { activa: boolean; acento?: Acento; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-current={activa ? "page" : undefined}
      className={`-mb-px whitespace-nowrap border-b-2 px-2.5 py-1.5 ${activa ? `${ACENTO[acento].texto} border-current font-semibold` : "border-transparent text-ink-secondary hover:text-ink-primary"}`}>
      {children}
    </button>
  );
}
