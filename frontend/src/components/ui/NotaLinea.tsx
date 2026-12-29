/** Texto explicativo de una sola línea (plantilla minimalista 29/12/2026): letra chica, cortado con "…" si no
 * entra y completo al pasar el mouse. Reemplaza los párrafos de ayuda permanentes de varias líneas. */
export function NotaLinea({ children, className = "" }: { children: string; className?: string }) {
  return (
    <p title={children} className={`truncate text-xs text-ink-secondary ${className}`.trim()}>
      {children}
    </p>
  );
}
