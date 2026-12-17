"use client";

import { useRef, useState } from "react";

import { cursorTrasFormatear, formatearImporteTipeado, formatNumero, normalizarNumeroPegado, parseNumeroLocal } from "@/lib/format";

/**
 * Celda de grilla numérica: el padre sigue guardando el texto que escribe el
 * usuario (ej. "60717,34", como en un editor tipo planilla), pero cuando la
 * celda no tiene foco se muestra con la convención del sistema (miles ".",
 * decimales ","): "60.717,34". Con foco muestra el texto crudo.
 */
export function CeldaNumerica({
  value,
  onChange,
  onPaste,
  className,
  minDecimales = 0,
  maxDecimales = 3,
  placeholder,
  moneda,
}: {
  value: string;
  onChange: (value: string) => void;
  onPaste?: (e: React.ClipboardEvent<HTMLInputElement>) => void;
  className?: string;
  minDecimales?: number;
  maxDecimales?: number;
  placeholder?: string;
  /** 17/12/2026: celdas de precio/importe muestran el símbolo de la moneda (también al tipear). */
  moneda?: "Pesos" | "Dolares";
}) {
  const [focused, setFocused] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  const prefijo = moneda === "Dolares" ? "us$ " : moneda ? "$ " : "";
  const mostrar = focused
    ? `${prefijo}${value}`
    : value.trim() === ""
      ? ""
      : `${prefijo}${formatNumero(parseNumeroLocal(value), { min: minDecimales, max: maxDecimales })}`;
  return (
    <input
      className={className}
      inputMode="decimal"
      value={mostrar}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      ref={ref}
      onChange={(e) => {
        // 17/12/2026 (Sergio): puntos de miles mientras se escribe; el cursor queda en su lugar.
        const crudo = e.target.value.replace(/^\s*(us)?\$\s?/i, "");
        const corrido = e.target.value.length - crudo.length;
        const nuevo = formatearImporteTipeado(normalizarNumeroPegado(crudo), maxDecimales);
        const pos = prefijo.length + cursorTrasFormatear(crudo, Math.max(0, (e.target.selectionStart ?? e.target.value.length) - corrido), nuevo);
        onChange(nuevo);
        requestAnimationFrame(() => ref.current?.setSelectionRange(pos, pos));
      }}
      onPaste={onPaste}
      placeholder={placeholder}
    />
  );
}
