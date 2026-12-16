const TONE_CLASSES = {
  success: "bg-status-success-bg text-status-success",
  warning: "bg-status-warning-bg text-status-warning",
  danger: "bg-status-danger-bg text-status-danger",
  neutral: "bg-status-neutral-bg text-status-neutral",
} as const;

export type BadgeTone = keyof typeof TONE_CLASSES;

/**
 * Pill de estado con color semántico (design/agroux-frontend-redesign.md
 * §4.2). Usar para cualquier campo de estado o resultado categórico
 * (cobrado/pendiente/vencido, origen resuelto/no disponible, etc.) en vez
 * de texto plano.
 */
export function StatusBadge({ label, tone, icono = false }: { label: string; tone: BadgeTone; icono?: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-sm px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {icono && (
        <svg width="10" height="10" viewBox="0 0 16 16" aria-hidden className="fill-current">
          <path d="M8 1 15 14H1L8 1Zm-.8 5v4h1.6V6H7.2Zm0 5v1.6h1.6V11H7.2Z" />
        </svg>
      )}
      {label}
    </span>
  );
}
