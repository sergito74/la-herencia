/**
 * Barra de filtros (plantilla minimalista 29/12/2026): UNA sola fila de ~34px, sin recuadro, con la etiqueta al
 * lado del campo, "Buscar" secundario y la acción principal del listado a la derecha (prop `acciones`).
 * Los selectores de contacto dentro de la barra se acomodan solos (etiqueta en línea, ancho fijo).
 */
export function FilterBar({
  onSubmit,
  acciones,
  children,
}: {
  onSubmit: (e: React.FormEvent) => void;
  /** Acción principal del listado (ej. "+ Nueva liquidación"), alineada a la derecha en la misma fila. */
  acciones?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <form
      onSubmit={onSubmit}
      className={
        "flex min-h-[2.125rem] flex-wrap items-center gap-x-3 gap-y-1.5 " +
        "[&_.contacto-select]:w-72 [&_.contacto-select]:max-w-full [&_.contacto-select]:flex-none [&_.contacto-select]:flex-row [&_.contacto-select]:items-center [&_.contacto-select]:gap-1.5 " +
        "[&_.contacto-select-label]:whitespace-nowrap [&_.contacto-select-label]:text-xs [&_.contacto-select-label]:font-medium [&_.contacto-select>div]:min-w-0 [&_.contacto-select>div]:flex-1"
      }
    >
      {children}
      {acciones && <div className="ml-auto flex items-center gap-2">{acciones}</div>}
    </form>
  );
}

export function FilterField({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-none items-center gap-1.5 whitespace-nowrap text-xs font-medium text-ink-secondary [&>input]:w-44 [&>input[type=date]]:w-36 [&>select]:w-auto [&>select]:max-w-[12rem]">
      {label}
      {children}
    </label>
  );
}

export const filterInputClass =
  "h-8 rounded-md border border-border bg-surface px-2 py-1 text-sm text-ink-primary focus:border-ink-secondary focus:outline-none focus:ring-2 focus:ring-agro/20";

export function FilterSubmitButton({
  children = "Buscar",
  className = "",
}: {
  children?: React.ReactNode;
  /** Ej. "ml-auto" para alinearlo a la derecha del renglón donde cae. */
  className?: string;
}) {
  return (
    <button
      type="submit"
      className={`inline-flex h-8 items-center justify-center rounded-md border border-border bg-surface px-3 text-sm font-medium text-ink-primary hover:bg-surface-sunken ${className}`}
    >
      {children}
    </button>
  );
}
