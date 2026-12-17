"use client";

import { useEffect, useRef, useState } from "react";

import {
  cursorTrasFormatear,
  formatMoneda,
  formatearImporteTipeado,
  normalizarNumeroPegado,
  numeroAEdicionLocal,
  parseNumeroLocal,
  type MonedaFormato,
} from "@/lib/format";

/**
 * Input numérico editable que respeta la convención de formato de moneda
 * del resto de la app ($ / us$, miles ".", decimales ",") — mientras no
 * tiene foco muestra el valor formateado; al enfocar, pasa a edición en
 * crudo (sin prefijo) para no pelear con el tipeo. El pegado normaliza
 * automáticamente valores en formato US ("60,717.34" → "60717,34").
 */
export function MoneyInput({
  value,
  onChange,
  moneda,
  className,
  ...rest
}: {
  "aria-label"?: string;
  disabled?: boolean;
  required?: boolean;
  id?: string;
  value: number;
  onChange: (value: number) => void;
  moneda: MonedaFormato;
  className?: string;
}) {
  const [focused, setFocused] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  // 17/12/2026 (Sergio): también al tipear se ve el símbolo de la moneda y los puntos de miles.
  const prefijo = moneda === "Dolares" ? "us$ " : "$ ";
  const [texto, setTexto] = useState(value ? numeroAEdicionLocal(value) : "");

  useEffect(() => {
    if (!focused) setTexto(value ? numeroAEdicionLocal(value) : "");
  }, [value, focused]);

  return (
    <input
      {...rest}
      type="text"
      inputMode="decimal"
      className={className}
      value={focused ? `${prefijo}${texto}` : formatMoneda(value || 0, moneda)}
      onFocus={() => {
        setFocused(true);
        setTexto(value ? formatearImporteTipeado(numeroAEdicionLocal(value)) : "");
      }}
      ref={ref}
      onChange={(e) => {
        const crudo = e.target.value.replace(/^\s*(us)?\$\s?/i, "");
        const corrido = e.target.value.length - crudo.length;
        const nuevo = formatearImporteTipeado(normalizarNumeroPegado(crudo));
        const pos = prefijo.length + cursorTrasFormatear(crudo, Math.max(0, (e.target.selectionStart ?? e.target.value.length) - corrido), nuevo);
        setTexto(nuevo);
        requestAnimationFrame(() => ref.current?.setSelectionRange(pos, pos));
      }}
      onBlur={() => {
        setFocused(false);
        onChange(parseNumeroLocal(texto));
      }}
      onPaste={(e) => {
        e.preventDefault();
        setTexto(formatearImporteTipeado(normalizarNumeroPegado(e.clipboardData.getData("text"))));
      }}
    />
  );
}
