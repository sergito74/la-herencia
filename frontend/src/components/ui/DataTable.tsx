"use client";

import { Flotante } from "@/components/ui/Flotante";
import { useEffect, useMemo, useRef, useState } from "react";

import { EmptyState } from "@/components/ui/States";
import { formatCantidad, esMontoNegativo } from "@/lib/format";
import { ACENTO, type Acento } from "@/lib/acentos";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  /** Aplica `.font-data` (tabular-nums) — usar en toda columna numérica/fecha/moneda. */
  numeric?: boolean;
  /** Por defecto ninguna celda envuelve su contenido a una segunda línea
   * (pedido explícito del usuario, 2026-09-28: ningún valor debe cortarse
   * o seguir en la fila de abajo). Marcar `wrap: true` solo en columnas de
   * texto libre genuinamente largo (descripción, detalle, comentarios). */
  wrap?: boolean;
  /** Ancho de la columna (clase Tailwind, ej. "w-24"); se usa con `layout="fixed"`. Sin ancho, toma lo que sobra. */
  width?: string;
  render: (row: T) => React.ReactNode;
  /** Si se define, la columna admite ordenamiento por click en el header. */
  sortValue?: (row: T) => string | number | null;
}

export type SortState = { key: string; direction: "asc" | "desc" } | null;

interface DataTableProps<T> {
  columns: DataTableColumn<T>[];
  rows: T[];
  keyField: (row: T) => React.Key;
  emptyMessage: string;
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  /**
   * Resalta y hace scroll hacia la fila cuya `keyField()` coincida — usado
   * para los links bidireccionales desde Cuenta Corriente hacia su
   * módulo de origen (design/erp-module-architecture.md §3.3/§3.4).
   */
  highlightKey?: React.Key | null;
  /**
   * Ordenamiento controlado por el padre (ej. el backend ordena y
   * pagina) — si se pasan `sort`+`onSortChange`, se usan estos en vez del
   * estado interno, y las filas recibidas NO se reordenan localmente (se
   * asume que ya vienen ordenadas). Sin estos props, se mantiene el
   * comportamiento anterior: ordena solo las filas de la página cargada,
   * sin volver a consultar el servidor.
   */
  sort?: SortState;
  onSortChange?: (sort: SortState) => void;
  /** "fixed": la tabla nunca pasa del ancho de la pantalla (sin scroll horizontal); las columnas
   * con `width` quedan fijas y el resto se reparte lo que sobra. */
  layout?: "auto" | "fixed";
  /** Títulos de columna fijos al bajar por la página (solo con layout "fixed"). */
  stickyHeader?: boolean;
  /** Clase extra por fila (ej. anulados tachados). */
  rowClassName?: (row: T) => string | undefined;
  /** Spec 051: clic en la fila (fuera de links, botones y campos) abre el detalle, típicamente en un panel lateral. */
  onRowClick?: (row: T) => void;
  /** Spec 051: acciones de la fila en un menú "⋯" al final, en lugar de links sueltos. */
  rowActions?: (row: T) => FilaAccion[];
  /** Fila marcada como abierta (la que se ve en el panel). */
  selectedKey?: React.Key | null;
  /** Color de acento (Cajas y socios): cabecera con fondo de acento y filas alternadas suaves. */
  acento?: Acento;
}

export type FilaAccion = { label: string; href?: string; onClick?: () => void; peligro?: boolean };

const INTERACTIVO = "a,button,input,select,textarea,label,[role=button]";

/** Menú "⋯" de acciones de una fila. */
function MenuFila({ acciones }: { acciones: FilaAccion[] }) {
  const [abierto, setAbierto] = useState(false);
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => { if (caja.current && !caja.current.contains(e.target as Node)) setAbierto(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setAbierto(false); };
    document.addEventListener("mousedown", fuera); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", fuera); document.removeEventListener("keydown", esc); };
  }, [abierto]);
  if (!acciones.length) return null;
  return (
    <div className="relative inline-block text-left" ref={caja}>
      <button type="button" aria-label="Acciones" aria-haspopup="menu" aria-expanded={abierto} onClick={() => setAbierto((v) => !v)}
        className="flex h-7 w-7 items-center justify-center rounded-md text-ink-secondary hover:bg-surface-sunken hover:text-ink-primary">⋯</button>
      <Flotante ancla={caja} abierto={!!(abierto)} alinear="derecha" className="min-w-[11rem] rounded-md border border-border bg-surface py-1 shadow-lg">
<div role="menu" >
          {acciones.map((a) => a.href
            ? <a key={a.label} role="menuitem" href={a.href} className={`block px-3 py-1.5 text-sm hover:bg-surface-sunken ${a.peligro ? "text-status-danger" : "text-ink-primary"}`}>{a.label}</a>
            : <button key={a.label} type="button" role="menuitem" onClick={() => { setAbierto(false); a.onClick?.(); }}
                className={`block w-full px-3 py-1.5 text-left text-sm hover:bg-surface-sunken ${a.peligro ? "text-status-danger" : "text-ink-primary"}`}>{a.label}</button>)}
        </div>
</Flotante>
    </div>
  );
}

/**
 * Tabla de datos densa con ordenamiento por columna y paginación
 * (design/agroux-frontend-redesign.md §4.1).
 */
export function DataTable<T>({
  columns,
  rows,
  keyField,
  emptyMessage,
  page,
  pageSize,
  total,
  onPageChange,
  highlightKey,
  sort: controlledSort,
  onSortChange,
  layout = "auto",
  stickyHeader = true,
  rowClassName,
  onRowClick,
  rowActions,
  selectedKey,
  acento,
}: DataTableProps<T>) {
  const fijo = layout === "fixed";
  const [internalSort, setInternalSort] = useState<SortState>(null);
  const controlado = onSortChange != null;
  const sort = controlado ? controlledSort ?? null : internalSort;
  const highlightRef = useRef<HTMLTableRowElement | null>(null);
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  useEffect(() => {
    if (highlightKey != null && highlightRef.current) {
      highlightRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightKey]);

  const sortedRows = useMemo(() => {
    if (controlado) return rows; // ya viene ordenado por el servidor
    if (!sort) return rows;
    const column = columns.find((c) => c.key === sort.key);
    if (!column?.sortValue) return rows;
    const factor = sort.direction === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const va = column.sortValue!(a);
      const vb = column.sortValue!(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      if (va < vb) return -1 * factor;
      if (va > vb) return 1 * factor;
      return 0;
    });
  }, [rows, sort, columns, controlado]);

  function toggleSort(column: DataTableColumn<T>) {
    if (!column.sortValue) return;
    const next: SortState =
      sort?.key !== column.key
        ? { key: column.key, direction: "asc" }
        : sort.direction === "asc"
          ? { key: column.key, direction: "desc" }
          : null;
    if (controlado) onSortChange!(next);
    else setInternalSort(next);
  }

  if (rows.length === 0) {
    return <EmptyState message={emptyMessage} />;
  }

  return (
    <div className="space-y-3">
      {/* 19/11/2026 (Sergio): los títulos de columna no se pierden al bajar. Con ancho fijo quedan bajo la barra de
          navegación; si la tabla es más ancha que la pantalla, la tabla scrollea dentro de su marco con los títulos fijos. */}
      <div className={`${fijo ? "" : `overflow-auto ${stickyHeader ? "max-h-[calc(100vh-7rem)] " : ""}`}rounded-md border border-border bg-surface`}>
        <table className={`${fijo ? "w-full table-fixed" : "min-w-full"} divide-y divide-border text-sm`}>
          {fijo && <colgroup>{columns.map((c) => <col key={c.key} className={c.width} />)}</colgroup>}
          <thead className={`${acento ? `${ACENTO[acento].cabeceraTabla} text-[11px]` : "bg-surface-sunken"} text-left ${stickyHeader ? `sticky ${fijo ? "top-[45px]" : "top-0"} z-10 shadow-[0_1px_0_var(--color-border,#e5e5e5)]` : ""}`}>
            <tr>
              {columns.map((col) => {
                const active = sort?.key === col.key;
                return (
                  <th
                    key={col.key}
                    title={col.sortValue ? "Ordenar por esta columna" : undefined}
                    className={`${fijo ? "px-2" : "px-3"} py-1.5 whitespace-nowrap ${acento ? "font-semibold" : "font-medium text-ink-secondary"} ${
                      col.align === "right" ? "text-right" : "text-left"
                    } ${col.sortValue ? "cursor-pointer select-none hover:text-ink-primary" : ""}`}
                    onClick={() => toggleSort(col)}
                  >
                    <span className="inline-flex items-center gap-1">
                      {col.header}
                      {col.sortValue && (
                        <span className={`text-[0.6rem] leading-none ${active ? "text-finance" : "text-ink-muted"}`}>
                          {active ? (sort!.direction === "asc" ? "▲" : "▼") : "⇅"}
                        </span>
                      )}
                    </span>
                  </th>
                );
              })}
              {rowActions && <th className="w-10" aria-label="Acciones" />}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {sortedRows.map((row) => {
              const key = keyField(row);
              const isHighlighted = highlightKey != null && String(key) === String(highlightKey);
              return (
                <tr
                  key={key}
                  ref={isHighlighted ? highlightRef : undefined}
                  onClick={onRowClick ? (e) => { if (!(e.target as HTMLElement).closest(INTERACTIVO)) onRowClick(row); } : undefined}
                  className={`${isHighlighted ? "bg-status-warning-bg" : selectedKey != null && String(key) === String(selectedKey) ? "bg-agro-light" : `${acento ? ACENTO[acento].zebra : ""} hover:bg-surface-sunken`} ${onRowClick ? "cursor-pointer" : ""} ${rowClassName?.(row) ?? ""}`}
                >
                  {columns.map((col) => { const contenido = col.render(row); return (
                    <td
                      key={col.key}
                      className={`${fijo ? "px-2" : "px-3"} py-1.5 ${col.align === "right" ? "text-right" : ""} ${
                        col.numeric ? "font-data" : ""
                      } ${col.numeric && esMontoNegativo(contenido) ? "text-status-danger" : ""} ${col.wrap ? "break-words align-top" : fijo && !col.numeric ? "truncate" : "whitespace-nowrap"} ${fijo ? "align-top" : ""}`}
                      title={fijo && !col.wrap && !col.numeric && typeof contenido === "string" ? contenido : undefined}
                    >
                      {!fijo && !col.wrap && !col.numeric && typeof contenido === "string" && contenido.length > 32
                        ? <span className="block max-w-[20rem] truncate" title={contenido}>{contenido}</span>
                        : contenido}
                    </td>
                  ); })}
                  {rowActions && <td className="px-1 py-1 text-right"><MenuFila acciones={rowActions(row)} /></td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-sm text-ink-secondary">
        <span>
          Página {page} de {totalPages} — {formatCantidad(total)} resultados
        </span>
        <div className="flex gap-2">
          <button
            className="inline-flex h-8 items-center rounded-md px-3 text-sm border border-border disabled:opacity-40"
            disabled={page <= 1}
            onClick={() => onPageChange(Math.max(1, page - 1))}
          >
            Anterior
          </button>
          <button
            className="inline-flex h-8 items-center rounded-md px-3 text-sm border border-border disabled:opacity-40"
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
          >
            Siguiente
          </button>
        </div>
      </div>
    </div>
  );
}
