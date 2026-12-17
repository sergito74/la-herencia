"use client";

import { useEffect } from "react";

/**
 * 17/12/2026 (Sergio): en todos los campos numéricos, el punto que se tipea es el separador decimal
 * (como en el teclado numérico). Se convierte en coma; los puntos de miles los pone el campo solo.
 * Aplica a todo input con inputMode="decimal" (MoneyInput, NumberInput, CeldaNumerica, grillas, etc.).
 */
export function PuntoDecimal() {
  useEffect(() => {
    function alTeclear(e: KeyboardEvent) {
      if (e.key !== "." && e.key !== "Decimal" && e.code !== "NumpadDecimal") return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const el = e.target;
      if (!(el instanceof HTMLInputElement) || el.inputMode !== "decimal" || el.readOnly || el.disabled) return;
      e.preventDefault();
      const desde = el.selectionStart ?? el.value.length;
      const hasta = el.selectionEnd ?? desde;
      // Ya hay coma decimal fuera de lo seleccionado: no se agrega otra.
      if ((el.value.slice(0, desde) + el.value.slice(hasta)).includes(",")) return;
      const nuevo = `${el.value.slice(0, desde)},${el.value.slice(hasta)}`;
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(el, nuevo);
      el.setSelectionRange(desde + 1, desde + 1);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
    document.addEventListener("keydown", alTeclear, true);
    return () => document.removeEventListener("keydown", alTeclear, true);
  }, []);
  return null;
}
