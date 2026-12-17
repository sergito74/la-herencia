import { formatMoneda } from "@/lib/format";

/** Saldo con signo (17/12/2026, Sergio): sin etiqueta al lado; el signo dice el sentido y los negativos van en rojo.
 * `negativo`/`positivo` quedan como texto de ayuda al pasar el mouse. */
export function Saldo({ valor, moneda = "Pesos", negativo, positivo, className = "" }: {
  valor: number | null | undefined;
  moneda?: "Pesos" | "Dolares";
  negativo?: string;
  positivo?: string;
  /** Sin uso desde 17/12/2026 (siempre con signo); se mantiene por compatibilidad. */
  absoluto?: boolean;
  className?: string;
}) {
  if (valor == null) return <span className="text-ink-muted">—</span>;
  if (Math.abs(valor) < 0.005) return <span className={`font-data tabular-nums text-ink-muted ${className}`}>{formatMoneda(0, moneda)}</span>;
  return (
    <span title={valor < 0 ? negativo : positivo}
      className={`font-data whitespace-nowrap tabular-nums ${valor < 0 ? "text-status-danger" : "text-ink-primary"} ${className}`}>
      {formatMoneda(valor, moneda)}
    </span>
  );
}
