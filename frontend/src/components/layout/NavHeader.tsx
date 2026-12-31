"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { pantallasDelRol, useVersionMovil } from "@/lib/versionMovil";
import { apiGet, apiPost } from "@/services/apiClient";
import { getResumenBoveda } from "@/services/bovedaApi";
import { getResumen } from "@/services/descargaPeajesApi";
import { getResumenNuevos, type ResumenNuevos } from "@/services/documentosNuevosApi";

interface NavLeaf {
  href: string;
  label: string;
  /** Activo solo con la ruta exacta (ej. "/compras" no se marca dentro de "/compras/descarga-peajes"). */
  exact?: boolean;
  /** Contador opcional (pendientes de la descarga de peajes, 037). */
  badge?: "peajes" | "revisar";
  /** Documentos nuevos para revisar de este módulo (043): el número lleva a la vista "Nuevos para revisar". */
  nuevos?: AvisoNuevos;
  /** Encabezado de sección que se muestra arriba de este ítem dentro del menú desplegable. */
  grupo?: string;
  /** Otras rutas que pertenecen a este ítem (pestañas de la misma sección). */
  otras?: string[];
}

/** Clave del resumen de documentos nuevos; Compras suma lo "sin clasificar" (se revisa desde Compras). */
type AvisoNuevos = "compras" | "ventas" | "granos" | "tesoreria" | "cuentasCorrientes" | "impuestos" | "pagos" | "remitos";

function cantidadNuevos(r: ResumenNuevos | undefined, aviso: AvisoNuevos | undefined): number {
  if (!r || !aviso) return 0;
  return aviso === "compras" ? r.compras + r.sinClasificar : (r[aviso] ?? 0);
}

interface NavItem {
  href: string;
  label: string;
  icon: JSX.Element;
  submenu?: NavLeaf[];
  disabled?: boolean;
  disabledTitle?: string;
  /** Visible solo para el rol Administrador (bóveda de portales, 042). */
  soloAdmin?: boolean;
  /** Activo solo con la ruta exacta. */
  exact?: boolean;
}

/** Íconos SVG inline — sin agregar dependencia nueva (constitución, principio
 * VII). Trazo simple 1.5px, 18x18, consistente con la densidad "administrativa"
 * del design system (design/agroux-frontend-redesign.md §2.3). */
const ICONS = {
  compras: (
    <path d="M4 6h16l-1.5 9.5a2 2 0 0 1-2 1.5H7.5a2 2 0 0 1-2-1.5L4 6Zm0 0-.5-2H2M9 10v3m6-3v3" />
  ),
  ventas: <path d="M4 18 10 12l4 4 6-7M14 8h6v6" />,
  finanzas: <path d="M12 3v18M6 7h9a3 3 0 0 1 0 6H9a3 3 0 0 0 0 6h9" />,
  personal: (
    <path d="M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M11 4a4 4 0 1 1 0 8 4 4 0 0 1 0-8Zm8 16v-2a4 4 0 0 0-3-3.87M16 4.13A4 4 0 0 1 16 11.87" />
  ),
  produccion: <path d="M12 3 4 9v12h16V9l-8-6Zm-4 18v-6h8v6" />,
  contactos: <path d="M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1" />,
  boveda: <path d="M6 11h12v10H6V11Zm2 0V7a4 4 0 1 1 8 0v4m-4 4v2" />,
  mensajes: <path d="M4 5h16v11H9l-5 4V5Z" />,
  bell: <path d="M6 8a6 6 0 1 1 12 0c0 4 1.5 5.5 1.5 5.5H4.5S6 12 6 8Zm4.5 9.5a1.5 1.5 0 0 0 3 0" />,
  chevron: <path d="m6 9 6 6 6-6" />,
};

function Icon({ children, className = "h-4 w-4" }: { children: JSX.Element; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

/**
 * Estructura de navegación por proceso de negocio, no por orden de
 * construcción — ver design/erp-module-architecture.md (reemplaza en
 * autoridad la agrupación anterior de design/agroux-frontend-redesign.md).
 *
 * Polish 2026-09-16: íconos por módulo + shell bar de dos franjas — patrón
 * confirmado en SAP Fiori (shell bar superior fija con branding/búsqueda/
 * notificaciones/usuario, franja de navegación separada) y en Odoo 17+
 * (top bar con identidad de app + selector, ver design/agroux-frontend-redesign.md
 * sección "2026-09-16 — Polish de navegación" para el detalle de research).
 */
const NAV_ITEMS: NavItem[] = [
  {
    href: "/compras",
    label: "Compras",
    icon: ICONS.compras,
    submenu: [
      { href: "/compras", label: "Compras", exact: true, nuevos: "compras" },
      { href: "/compras/descarga-peajes", label: "Descarga de peajes", badge: "peajes" },
      // 18/11/2026 (Sergio): la imputación abarca todas las compras, no solo los cultivos.
      { href: "/imputacion/documentos", label: "Imputación de compras", badge: "revisar", otras: ["/imputacion"] },
    ],
  },
  {
    href: "/ventas/hacienda",
    label: "Ventas",
    icon: ICONS.ventas,
    submenu: [
      { href: "/ventas/hacienda", label: "Hacienda", nuevos: "ventas" },
      { href: "/ventas/granos", label: "Granos", nuevos: "granos" },
      { href: "/ventas/pastaje", label: "Pastaje" },
    ],
  },
  {
    href: "/finanzas",
    label: "Finanzas",
    icon: ICONS.finanzas,
    submenu: [
      { href: "/finanzas/ordenes-pago?tab=pendientes", label: "Facturas a pagar" },
      { href: "/finanzas/ordenes-pago", label: "Órdenes de pago y recibos", nuevos: "pagos" },
      { href: "/finanzas/tesoreria", label: "Tesorería", nuevos: "tesoreria" },
      { href: "/finanzas/cajas", label: "Cajas y socios" },
      { href: "/finanzas/flujo-caja-real", label: "Flujo de caja real" },
      { href: "/finanzas/flujo-caja-rubro", label: "Flujo de caja por rubro" },
      { href: "/finanzas/simulador", label: "Simulador" },
      { href: "/finanzas/facturas-esperadas", label: "Facturas esperadas" },
      { href: "/finanzas/cuentas-corrientes", label: "Cuentas corrientes", nuevos: "cuentasCorrientes" },
      { href: "/finanzas/tarjetas", label: "Tarjetas" },
      { href: "/finanzas/impuestos", label: "Impuestos y retenciones", nuevos: "impuestos" },
      { href: "/finanzas/arrendamientos", label: "Arrendamientos" },
      { href: "/finanzas/cotizaciones", label: "Cotizaciones (Dólar / INMAG)" },
    ],
  },
  {
    href: "/personal",
    label: "Personal",
    icon: ICONS.personal,
    submenu: [{ href: "/personal/remuneraciones", label: "Remuneraciones" }, { href: "/personal/trabajos-eventuales", label: "Trabajos eventuales" }],
  },
  {
    href: "/produccion",
    label: "Producción",
    icon: ICONS.produccion,
    submenu: [
      // 28/12/2026: menú reordenado (Campaña · Insumos · Resultados); Recuentos es una pestaña de Existencias, fuera de Ajustes.
      { href: "/produccion/planificacion", label: "Planificación agrícola", grupo: "Campaña" },
      { href: "/produccion/ordenes", label: "Órdenes de trabajo" },
      { href: "/produccion/entregas-granos", label: "Entregas de granos" },
      { href: "/produccion/remitos", label: "Remitos", grupo: "Insumos", nuevos: "remitos" },
      { href: "/produccion/stock", label: "Existencias de insumos", exact: true },
      { href: "/produccion/stock/recuentos", label: "Recuentos", otras: ["/produccion/stock/recuento"] },
      { href: "/produccion/resultado-cultivo", label: "Resultado de cultivo", grupo: "Resultados" },
      { href: "/produccion/ordenes/resultado-cultivo", label: "Costo por cultivo", otras: ["/produccion/contratistas"] },
      { href: "/produccion/estimador-costos", label: "Estimador de costo de implantación" },
    ],
  },
  {
    href: "/ganaderia/resultado",
    label: "Ganadería",
    icon: ICONS.produccion,
    submenu: [
      { href: "/ganaderia/resultado", label: "Resultado ganadero", grupo: "Gestión" },
      { href: "/ganaderia/stock", label: "Stock de hacienda", exact: true },
      { href: "/ganaderia/sanidad", label: "Sanidad animal", exact: true },
      { href: "/ganaderia/sanidad/tablero", label: "Tablero de Sanidad" },
      { href: "/ganaderia/sanidad/agenda", label: "Agenda sanitaria" },
      { href: "/ganaderia/cierre", label: "Valuación al cierre" },
      { href: "/ganaderia/controles", label: "Controles" },
      { href: "/ganaderia/configuracion", label: "Configuración" },
      { href: "/finanzas/flujo-caja-rubro?centro=Ganaderia", label: "Flujo de caja (reparto aproximado)" },
      { href: "/ganaderia/sanidad/aplicar", label: "Aplicar sanidad (celular)", grupo: "Campo" },
      { href: "/ganaderia/stock/recuento", label: "Recuento de hacienda (celular)" },
      { href: "/ventas/hacienda", label: "Ventas de hacienda", grupo: "Relacionado" },
      { href: "/ventas/pastaje", label: "Pastaje" },
      { href: "/finanzas/flujo-caja-rubro", label: "Flujo de caja por rubro" },
    ],
  },
  {
    href: "/contactos",
    label: "Contactos",
    icon: ICONS.contactos,
  },
  {
    href: "/boveda",
    label: "Portales",
    icon: ICONS.boveda,
    soloAdmin: true,
  },
  {
    href: "/whatsapp",
    label: "WhatsApp",
    icon: ICONS.mensajes,
    soloAdmin: true,
  },
];

/** 052 FR-017 / T084: menú reducido para el rol Campo (solo ve lo que puede usar desde el celular o el campo). */
const NAV_CAMPO: NavItem[] = [
  { href: "/ganaderia/sanidad/aplicar", label: "Aplicar sanidad", icon: ICONS.produccion },
  { href: "/ganaderia/stock/recuento", label: "Recuento hacienda", icon: ICONS.produccion },
  { href: "/produccion/stock/recuento", label: "Recuento insumos", icon: ICONS.compras },
  { href: "/ganaderia/sanidad", label: "Sanidad", icon: ICONS.produccion, exact: true },
  { href: "/ganaderia/sanidad/tablero", label: "Tablero de Sanidad", icon: ICONS.produccion },
  { href: "/ganaderia/sanidad/agenda", label: "Agenda sanitaria", icon: ICONS.produccion },
];

/** 052 FR-017: menú reducido para el rol Veterinario (preparado sin usuario activo). */
const NAV_VETERINARIO: NavItem[] = [
  { href: "/ganaderia/sanidad/aplicar", label: "Aplicar sanidad", icon: ICONS.produccion },
  { href: "/ganaderia/sanidad", label: "Sanidad", icon: ICONS.produccion, exact: true },
  { href: "/ganaderia/sanidad/tablero", label: "Tablero de Sanidad", icon: ICONS.produccion },
  { href: "/ganaderia/sanidad/agenda", label: "Agenda sanitaria", icon: ICONS.produccion },
];

function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Contador de la descarga de peajes (037, FR-020): pendientes de carga
 * manual + portales con error en su última corrida. Se consulta cada 5 min
 * y al volver a la pestaña; oculto si es 0. */
function usePendientesPeajes(habilitado: boolean): number {
  const { data } = useQuery({
    queryKey: ["descarga-peajes", "resumen"],
    queryFn: getResumen,
    enabled: habilitado,
    refetchInterval: 5 * 60 * 1000,
    refetchOnWindowFocus: true,
    retry: false,
  });
  return data ? data.pendientes + data.portalesConError : 0;
}

/** Contador de la bóveda (042, US6): portales con error o que requieren intervención y diferencias de
 * saldo sin revisar (lo pendiente de carga se avisa en cada módulo, 043). Solo Administrador. */
function useAvisosBoveda(habilitado: boolean): number {
  const { data } = useQuery({
    queryKey: ["boveda", "resumen"],
    queryFn: getResumenBoveda,
    enabled: habilitado,
    refetchInterval: 5 * 60 * 1000,
    refetchOnWindowFocus: true,
    retry: false,
  });
  return data?.total ?? 0;
}

/** Imputación de costos para revisar (050 US6): renglones de compra que esperan una decisión. Cada 5 min. */
function useRevisarImputacion(habilitado: boolean): number {
  const { data } = useQuery({
    queryKey: ["imputacion-revisar", "contador"],
    queryFn: () => apiGet<{ renglones: number; documentos: number; controlDiferencias?: number }>("/api/imputacion/revisar/contador"),
    enabled: habilitado,
    refetchInterval: 5 * 60 * 1000,
    refetchOnWindowFocus: true,
    retry: false,
  });
  return (data?.documentos ?? 0) + (data?.controlDiferencias ?? 0);
}

/** Documentos nuevos sin revisar por módulo (043). Se consulta cada 5 min y al volver a la pestaña. */
function useResumenNuevos(habilitado: boolean): ResumenNuevos | undefined {
  const { data } = useQuery({
    queryKey: ["documentos-nuevos", "resumen"],
    queryFn: getResumenNuevos,
    enabled: habilitado,
    refetchInterval: 5 * 60 * 1000,
    refetchOnWindowFocus: true,
    retry: false,
  });
  return data;
}

function Contador({ valor, titulo = "Pendientes de carga manual o portales con error", azul = false }:
  { valor: number; titulo?: string; azul?: boolean }) {
  if (!valor) return null;
  return (
    <span className={`ml-1 rounded-full px-1.5 text-[10px] font-semibold leading-4 text-white ${azul ? "bg-finance" : "bg-status-warning"}`} title={titulo}>
      {valor}
    </span>
  );
}

const TITULO_NUEVOS = "Documentos nuevos para revisar";
const TITULO_REVISAR = "Comprobantes para revisar o diferencias del control de costos";

function NavDropdown({ item, active, peajes, nuevos, revisar = 0 }:
  { item: NavItem; active: boolean; peajes: number; nuevos: ResumenNuevos | undefined; revisar?: number }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <div className="relative" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        type="button"
        className={`flex items-center gap-1.5 rounded-md shrink-0 whitespace-nowrap px-2 py-1.5 text-sm font-medium transition-colors min-[2200px]:gap-2 min-[2200px]:px-2.5 ${
          active
            ? "bg-nav-activo text-white"
            : "text-nav-item hover:bg-nav-activo hover:text-white"
        }`}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <Icon className="h-4 w-4 sm:hidden min-[2200px]:block">{item.icon}</Icon>
        {item.label}
        {item.submenu?.some((l) => l.badge === "peajes") && <Contador valor={peajes} />}
        {item.submenu?.some((l) => l.badge === "revisar") && <Contador valor={revisar} titulo={TITULO_REVISAR} />}
        <Contador azul titulo={TITULO_NUEVOS}
          valor={(item.submenu ?? []).reduce((n, l) => n + cantidadNuevos(nuevos, l.nuevos), 0)} />
        <Icon className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`}>{ICONS.chevron}</Icon>
      </button>
      {open && (
        <div className="absolute left-0 top-full z-10 min-w-[14rem] origin-top-left rounded-md border border-border bg-surface py-1 shadow-lg ring-1 ring-black/5 animate-[fadeIn_0.1s_ease-out]">
          {item.submenu!.map((leaf) => {
            const leafActive = leaf.exact ? pathname === leaf.href
              : isActive(pathname, leaf.href) || (leaf.otras ?? []).some((o) => isActive(pathname, o));
            const cantidad = cantidadNuevos(nuevos, leaf.nuevos);
            return (
              <div key={leaf.href}>
              {leaf.grupo && (
                <p className="mt-1 border-t border-border px-4 pb-1 pt-2 text-[11px] font-semibold text-ink-muted first:mt-0 first:border-t-0">
                  {leaf.grupo}
                </p>
              )}
              {/* 24/11/2026: el nombre lleva siempre a la pantalla del módulo (antes, con avisos pendientes, Compras
                  abría la revisión y no se podía llegar al listado); el número azul lleva a los avisos para revisar. */}
              <div className={`flex items-center px-4 py-2 text-sm ${
                leafActive ? "font-medium text-finance" : "text-ink-secondary hover:bg-surface-sunken hover:text-ink-primary"}`}>
                <Link href={leaf.badge === "revisar" && revisar ? "/imputacion/documentos?revisar=1" : leaf.href} className="flex-1">
                  {leaf.label}
                  {leaf.badge === "peajes" && <Contador valor={peajes} />}
                  {leaf.badge === "revisar" && <Contador valor={revisar} titulo={TITULO_REVISAR} />}
                </Link>
                {cantidad > 0 && (
                  <Link href={`${leaf.href}?nuevos=1`} title={TITULO_NUEVOS} aria-label={`${cantidad} documentos nuevos para revisar`}>
                    <Contador azul titulo={TITULO_NUEVOS} valor={cantidad} />
                  </Link>
                )}
              </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function NavHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const { usuario, logout } = useAuth();
  const rol = usuario?.rol;
  const esCampo = rol === "Campo";
  const esVeterinario = rol === "Veterinario";
  const esMenuReducido = esCampo || esVeterinario;
  const esCompleto = rol === "Administrador" || rol === "Lectura";

  const peajes = usePendientesPeajes(pathname !== "/login" && esCompleto);
  const avisosBoveda = useAvisosBoveda(pathname !== "/login" && rol === "Administrador");
  const nuevos = useResumenNuevos(pathname !== "/login" && esCompleto);
  const revisar = useRevisarImputacion(pathname !== "/login" && esCompleto);

  // Celular (< 640 px): el menú se pliega detrás de un botón (hamburguesa) y el encabezado queda fijo en una sola línea, para dejar la pantalla
  // a la tarea (recuento desde el campo, 10/12/2026). En escritorio no cambia nada.
  const [menuAbierto, setMenuAbierto] = useState(false);
  useEffect(() => setMenuAbierto(false), [pathname]);
  const version = useVersionMovil();

  if (pathname === "/login" || pathname.startsWith("/informes/")) return null;

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  // 11/12/2026: cierra el sistema entero (también deja de responder en el celular) sin tener que matar procesos.
  async function handleCerrarSistema() {
    if (!window.confirm("¿Cerrar La Herencia? Deja de funcionar también desde el celular hasta que se vuelva a abrir.")) return;
    try {
      await apiPost("/api/sistema/apagar", {});
    } catch {
      /* el servidor se cierra mientras responde */
    }
    document.body.innerHTML =
      '<p style="font-family:sans-serif;padding:2rem">La Herencia se cerró. Podés cerrar esta pestaña.</p>';
  }

  const itemsVisibles = version.movil
    ? pantallasDelRol(rol).map((x): NavItem => ({ href: x.href, label: x.label, exact: x.exact, icon: x.href.startsWith("/produccion") ? ICONS.compras : ICONS.produccion }))
    : esCampo
    ? NAV_CAMPO
    : esVeterinario
      ? NAV_VETERINARIO
      : NAV_ITEMS.filter((item) => !item.soloAdmin || rol === "Administrador");

  return (
    <header className="sticky top-0 z-40 border-b border-nav-borde bg-nav print:hidden">
      {/* Una sola franja en escritorio (pedido 2026-09-17); en pantallas angostas (celular 360 px, 052 T084/T085)
          envuelve sin generar scroll horizontal. */}
      <div className="flex min-h-[2.75rem] w-full flex-wrap items-center justify-between gap-2 px-3 py-1 sm:px-4 lg:flex-nowrap lg:gap-3">
        <div className="flex w-full min-w-0 flex-wrap items-center gap-2 sm:w-auto sm:flex-1 sm:gap-4 lg:flex-nowrap">
          <Link
            href={esMenuReducido ? "/ganaderia/sanidad/aplicar" : "/"}
            className="flex shrink-0 items-center gap-2 text-sm font-semibold text-white"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-agro text-[11px] text-white">
              LH
            </span>
            <span className="lg:hidden min-[1600px]:inline">La Herencia</span>
          </Link>
          {/* 18/11/2026: sin el selector "próximamente" (solo en pantallas muy anchas) y con menos relleno, la navegación no pisa el bloque derecho (Bóveda quedaba debajo del selector). */}
          <button
            type="button"
            onClick={() => setMenuAbierto((v) => !v)}
            aria-expanded={menuAbierto}
            aria-label={menuAbierto ? "Cerrar menú" : "Abrir menú"}
            className="ml-auto flex h-10 w-10 items-center justify-center rounded-md text-nav-item hover:bg-nav-activo hover:text-white sm:hidden"
          >
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden>
              {menuAbierto ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
            </svg>
          </button>
          <nav className={`${menuAbierto ? "flex w-full flex-col items-stretch" : "hidden"} min-w-0 gap-0.5 sm:flex sm:w-auto sm:flex-row sm:flex-wrap sm:items-center lg:flex-nowrap`}>
            {itemsVisibles.map((item) => {
              if (item.disabled) {
                return (
                  <span
                    key={item.href}
                    title={item.disabledTitle}
                    className="flex cursor-not-allowed items-center gap-2 rounded-md px-3 py-1.5 text-sm text-nav-borde"
                  >
                    <Icon>{item.icon}</Icon>
                    {item.label}
                  </span>
                );
              }

              const active = item.exact
                ? pathname === item.href
                : isActive(pathname, item.href) ||
                  (item.submenu?.some(
                    (leaf) =>
                      (leaf.exact ? pathname === leaf.href : isActive(pathname, leaf.href)) ||
                      (leaf.otras ?? []).some((o) => isActive(pathname, o)),
                  ) ??
                    false);

              if (item.submenu) {
                return <NavDropdown key={item.href} item={item} active={active} peajes={peajes} nuevos={nuevos} revisar={revisar} />;
              }

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1.5 text-sm font-medium transition-colors min-[2200px]:px-2.5 ${
                    active
                      ? "bg-nav-activo text-white"
                      : "text-nav-item hover:bg-nav-activo hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 sm:hidden min-[2200px]:block">{item.icon}</Icon>
                  {item.label}
                  {item.soloAdmin && item.href === "/boveda" && <Contador valor={avisosBoveda} />}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className={`${menuAbierto ? "flex" : "hidden"} shrink-0 items-center gap-2 sm:flex sm:gap-3`}>
          {!esMenuReducido && (
            <button
              type="button"
              onClick={() => window.dispatchEvent(new Event("abrir-busqueda"))}
              title="Buscar en todo el sistema (Ctrl+K)"
              aria-label="Buscar (Ctrl+K)"
              className="inline-flex h-7 items-center gap-2 rounded-md p-1.5 text-nav-item hover:text-white xl:w-52 xl:border xl:border-nav-borde xl:px-2.5 xl:text-xs"
            >
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={1.8} aria-hidden><circle cx="11" cy="11" r="6" /><path d="m20 20-4.5-4.5" /></svg>
              <span className="hidden flex-1 items-center justify-between xl:flex">Buscar… <kbd className="rounded border border-nav-borde px-1 font-sans text-[10px]">Ctrl K</kbd></span>
            </button>
          )}
          {usuario && (
            <MenuUsuario
              nombre={usuario.nombre ?? usuario.usuario}
              rol={usuario.rol}
              versionCelular={version.angosta ? { completa: version.completa, cambiar: () => version.setCompleta(!version.completa) } : undefined}
              onSalir={handleLogout}
              onCerrarSistema={rol === "Administrador" && !version.angosta ? handleCerrarSistema : undefined}
            />
          )}
        </div>
      </div>
    </header>
  );
}

/** Usuario como círculo con iniciales y menú (plantilla minimalista 29/12/2026). */
function MenuUsuario({ nombre, rol, versionCelular, onSalir, onCerrarSistema }: {
  nombre: string;
  rol: string;
  versionCelular?: { completa: boolean; cambiar: () => void };
  onSalir: () => void;
  onCerrarSistema?: () => void;
}) {
  const [abierto, setAbierto] = useState(false);
  const iniciales = nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("") || "?";
  const item = "block w-full px-3 py-1.5 text-left text-sm text-ink-primary hover:bg-surface-sunken";
  return (
    <div className="relative" onMouseLeave={() => setAbierto(false)}>
      <button type="button" onClick={() => setAbierto((v) => !v)} aria-expanded={abierto} title={`${nombre} (${rol})`}
        className="flex h-7 w-7 items-center justify-center rounded-full bg-agro text-[11px] font-semibold text-white ring-1 ring-nav-borde hover:ring-white/40">
        {iniciales}
      </button>
      {abierto && (
        <div className="absolute right-0 top-full z-50 min-w-[12rem] pt-1">
          <div className="rounded-md border border-border bg-surface py-1 shadow-lg">
            <p className="border-b border-border px-3 pb-1.5 pt-1 text-sm font-medium text-ink-primary">
              {nombre}<span className="block text-xs font-normal text-ink-secondary">{rol}</span>
            </p>
            {versionCelular && (
              <button type="button" className={item} onClick={versionCelular.cambiar}>
                {versionCelular.completa ? "Versión celular" : "Versión completa"}
              </button>
            )}
            <button type="button" className={item} onClick={onSalir}>Cerrar sesión</button>
            {onCerrarSistema && <button type="button" className={item} onClick={onCerrarSistema}>Cerrar sistema</button>}
          </div>
        </div>
      )}
    </div>
  );
}
