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
}: {
  value: string;
  onChange: (value: string) => void;
  onPaste?: (e: React.ClipboardEvent<HTMLInputElement>) => void;
  className?: string;
  minDecimales?: number;
  maxDecimales?: number;
  placeholder?: string;
}) {
  const [focused, setFocused] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  const mostrar =
    focused || value.trim() === "" ? value : formatNumero(parseNumeroLocal(value), { min: minDecimales, max: maxDecimales });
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
        const crudo = e.target.value;
        const nuevo = formatearImporteTipeado(normalizarNumeroPegado(crudo), maxDecimales);
        const pos = cursorTrasFormatear(crudo, e.target.selectionStart ?? crudo.length, nuevo);
        onChange(nuevo);
        requestAnimationFrame(() => ref.current?.setSelectionRange(pos, pos));
      }}
      onPaste={onPaste}
      placeholder={placeholder}
    />
  );
}
