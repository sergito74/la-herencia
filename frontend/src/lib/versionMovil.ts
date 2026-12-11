"use client";

import { useEffect, useState } from "react";

/**
 * Versión para celular (10/12/2026): en pantallas angostas el sistema muestra SOLO las pantallas optimizadas
 * para el teléfono. Se puede pasar a la versión completa (queda guardado en ese teléfono) y volver.
 */
export type PantallaMovil = { href: string; label: string; descripcion: string; exact?: boolean };

export const PANTALLAS_MOVIL: PantallaMovil[] = [
  { href: "/produccion/stock/recuento", label: "Recuento insumos", descripcion: "Contar agroquímicos, semillas y fertilizantes" },
  { href: "/ganaderia/stock/recuento", label: "Recuento hacienda", descripcion: "Contar la hacienda por categoría" },
  { href: "/ganaderia/sanidad/aplicar", label: "Aplicar sanidad", descripcion: "Registrar vacunas y tratamientos" },
  { href: "/ganaderia/sanidad", label: "Sanidad", descripcion: "Avisos, plan y aplicaciones", exact: true },
  { href: "/ganaderia/sanidad/tablero", label: "Tablero de Sanidad", descripcion: "Qué toca ahora y qué viene" },
  { href: "/ganaderia/sanidad/agenda", label: "Agenda sanitaria", descripcion: "Calendario de actividades" },
];

/** Rol Veterinario: solo sanidad. */
export const PANTALLAS_VETERINARIO = PANTALLAS_MOVIL.filter((p) => p.href.startsWith("/ganaderia/sanidad"));

const CLAVE = "laHerencia.versionCompleta";
const EVENTO = "version-movil-cambio";
const CONSULTA = "(max-width: 639px)";

export function pantallasDelRol(rol: string | undefined): PantallaMovil[] {
  return rol === "Veterinario" ? PANTALLAS_VETERINARIO : PANTALLAS_MOVIL;
}

export function esPantallaMovil(pathname: string, pantallas: PantallaMovil[]): boolean {
  return pantallas.some((p) => pathname === p.href || (!p.exact && pathname.startsWith(`${p.href}/`)));
}

export function useVersionMovil() {
  const [angosta, setAngosta] = useState(false);
  const [completa, setCompletaState] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia(CONSULTA);
    const leer = () => {
      setAngosta(mq.matches);
      setCompletaState(window.localStorage.getItem(CLAVE) === "1");
    };
    leer();
    mq.addEventListener("change", leer);
    window.addEventListener(EVENTO, leer);
    return () => {
      mq.removeEventListener("change", leer);
      window.removeEventListener(EVENTO, leer);
    };
  }, []);
  const setCompleta = (v: boolean) => {
    if (v) window.localStorage.setItem(CLAVE, "1");
    else window.localStorage.removeItem(CLAVE);
    window.dispatchEvent(new Event(EVENTO));
  };
  return { angosta, completa, movil: angosta && !completa, setCompleta };
}
