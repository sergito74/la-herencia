/**
 * Contenedor estandarizado para los formularios de filtro repetidos en
 * cada módulo (design/agroux-frontend-redesign.md §4.6). Reemplaza el
 * `<form className="flex gap-2 rounded-lg border ...">` copiado a mano en
 * cada componente de listado.
 */
export function FilterBar({
  onSubmit,
  children,
}: {
  onSubmit: (e: React.FormEvent) => void;
  children: React.ReactNode;
}) {
  return (
    <form
      onSubmit={onSubmit}
      className="flex flex-wrap items-end gap-x-3 gap-y-2 rounded-md border border-border bg-surface px-3 py-2"
    >
      {children}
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
    <label className="flex flex-1 min-w-[10rem] flex-col gap-0.5 text-xs text-ink-secondary">
      {label}
      {children}
    </label>
  );
}

export const filterInputClass =
  "h-8 rounded-sm border border-border px-2 py-1 text-sm text-ink-primary focus:border-border-strong focus:outline-none";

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
      className={`inline-flex h-8 items-center justify-center rounded-md bg-accion px-3 text-sm font-medium text-white hover:bg-accion-hover ${className}`}
    >
      {children}
    </button>
  );
}
