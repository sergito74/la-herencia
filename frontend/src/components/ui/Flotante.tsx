"use client";

import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";

/**
 * Panel desplegable de posición fija, anclado debajo del elemento `ancla`. El portal vive dentro del diálogo
 * nativo cuando está abierto, porque `showModal()` deja el resto de la página fuera de su capa interactiva.
 * Fuera de un diálogo se usa <body>. Así ninguna lista queda tapada por encabezados fijos de grillas, tarjetas o paneles con
 * scroll (20/11/2026). Si abajo no hay lugar, se abre hacia arriba. Sigue al ancla al hacer scroll o
 * cambiar el tamaño de la ventana. Nunca se sale de la ventana por los costados: si no entra, se corre (09/12/2026).
 *
 * Los componentes cierran sus listas con un `mousedown` en `document` fuera de su contenedor: como el panel
 * ya no está dentro de ese contenedor, aquí se corta la propagación del `mousedown` para que un clic dentro
 * del panel no lo cierre.
 */
export function Flotante({
  ancla,
  abierto,
  children,
  className = "",
  alinear = "izquierda",
  anchoDelAncla = false,
  separacion = 4,
  maxAlto = 384,
}: {
  ancla: RefObject<HTMLElement | null>;
  abierto: boolean;
  children: ReactNode;
  className?: string;
  alinear?: "izquierda" | "derecha";
  /** El panel toma como mínimo el ancho del ancla (listas de un combo). */
  anchoDelAncla?: boolean;
  separacion?: number;
  /** Alto máximo en px (se achica si no hay lugar en la ventana). */
  maxAlto?: number;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top?: number; bottom?: number; left?: number; right?: number; minWidth?: number; maxHeight: number } | null>(null);

  useLayoutEffect(() => {
    if (!abierto) return;
    const calcular = () => {
      const el = ancla.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const alto = window.innerHeight;
      const abajo = alto - r.bottom - separacion - 8;
      const arriba = r.top - separacion - 8;
      const haciaArriba = abajo < 220 && arriba > abajo;
      setPos({
        ...(haciaArriba ? { bottom: alto - r.top + separacion } : { top: r.bottom + separacion }),
        ...(alinear === "derecha" ? { right: window.innerWidth - r.right } : { left: r.left }),
        minWidth: anchoDelAncla ? r.width : undefined,
        maxHeight: Math.min(maxAlto, Math.max(haciaArriba ? arriba : abajo, 120)),
      });
    };
    calcular();
    window.addEventListener("scroll", calcular, true);
    window.addEventListener("resize", calcular);
    return () => {
      window.removeEventListener("scroll", calcular, true);
      window.removeEventListener("resize", calcular);
    };
  }, [abierto, ancla, alinear, anchoDelAncla, separacion, maxAlto]);

  // Si el panel se pasa del borde de la ventana, correrlo hacia adentro.
  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (!abierto || !pos || !panel) return;
    const r = panel.getBoundingClientRect();
    const ancho = window.innerWidth;
    if (r.right > ancho - 8 && pos.left != null) {
      const left = Math.max(8, ancho - 8 - r.width);
      if (Math.abs(left - pos.left) > 0.5) setPos({ ...pos, left });
    } else if (r.left < 8 && pos.right != null) {
      const right = Math.max(8, ancho - 8 - r.width);
      if (Math.abs(right - pos.right) > 0.5) setPos({ ...pos, right });
    }
  }, [abierto, pos]);

  if (!abierto || !pos || typeof document === "undefined") return null;
  const { maxHeight, ...lugar } = pos;
  const destino = ancla.current?.closest("dialog[open]") ?? document.body;
  return createPortal(
    <div
      ref={panelRef}
      className={className}
      style={{ position: "fixed", zIndex: 1000, ...lugar, maxHeight, maxWidth: "calc(100vw - 16px)", overflowY: "auto" }}
      onMouseDown={(e) => e.stopPropagation()}
    >
      {children}
    </div>,
    destino,
  );
}
