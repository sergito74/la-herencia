"use client";

import { Flotante } from "@/components/ui/Flotante";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";

import { fetchContactos, type Contacto, type TipoContacto } from "@/services/contactosApi";
import { filterInputClass } from "@/components/ui/FilterBar";

/**
 * Combobox de selección de contacto (cliente/proveedor/comprador/
 * consignatario/etc.), reemplazo del texto libre usado hasta ahora en los
 * filtros de Compras/Arrendamientos/Ventas Hacienda/Impuestos/
 * Remuneraciones (pedido explícito del usuario: "La seleccion de... debe
 * hacerse a través de listas desplegables").
 *
 * Reusa `/api/contactos` (búsqueda por razón social, opcionalmente
 * acotada por `tipoContacto`). Es de solo lectura desde este componente
 * — no crea contactos (eso vive en la página de alta de Contactos).
 */
export function ContactoSelect({
  value,
  razonSocial,
  onChange,
  tipoContacto,
  placeholder = "Buscar contacto…",
  label,
  inputClassName,
  ariaLabel,
}: {
  /** IdContacto seleccionado, o null si no hay selección. */
  value: number | null;
  /** Razón social a mostrar cuando `value` viene de afuera (ej. un filtro ya aplicado). */
  razonSocial?: string | null;
  onChange: (idContacto: number | null, razonSocial: string | null) => void;
  /** Uno o varios tipos válidos — ej. un proveedor de Compras admite
   * Proveedor/Multiple/Organismo/Empleado/Banco, no solo "Proveedor"
   * (si se restringe a uno solo, contactos válidos quedan sin poder
   * seleccionarse, y además compiten por los primeros N resultados con
   * tipos que ni siquiera son válidos para ese campo). */
  tipoContacto?: TipoContacto | TipoContacto[];
  placeholder?: string;
  label?: string;
  /** Clases extra del input (ej. versión compacta en formularios densos). */
  inputClassName?: string;
  /** Nombre accesible cuando el label visible lo pone el contenedor. */
  ariaLabel?: string;
}) {
  const [query, setQuery] = useState(razonSocial ?? "");
  const [isOpen, setIsOpen] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const listboxId = useId();
  const editandoSeleccion = useRef(false);

  useEffect(() => {
    if (editandoSeleccion.current && value == null) {
      editandoSeleccion.current = false;
      return;
    }
    setQuery(razonSocial ?? "");
  }, [razonSocial, value]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const tipos = tipoContacto == null ? undefined : Array.isArray(tipoContacto) ? tipoContacto : [tipoContacto];

  const { data, isFetching } = useQuery({
    queryKey: ["contactos-select", query, tipos],
    queryFn: () => fetchContactos({ q: query || undefined, tipoContacto: tipos, pageSize: 20 }),
    enabled: isOpen && query.length >= 2,
  });

  const items = data?.items ?? [];

  // El índice resaltado se resetea cada vez que cambian los resultados —
  // si no, queda "colgado" de una posición que ya no corresponde a nada.
  useEffect(() => {
    setHighlightedIndex(0);
  }, [items.length, query]);

  function handleSelect(contacto: Contacto) {
    onChange(contacto.idContacto, contacto.razonSocial);
    setQuery(contacto.razonSocial ?? "");
    setIsOpen(false);
  }

  function handleClear() {
    onChange(null, null);
    setQuery("");
  }

  /** Navegación de teclado del combo: flechas mueven el resaltado, Enter
   * y Tab seleccionan el resaltado (Tab sin `preventDefault`, así el foco
   * sigue avanzando naturalmente al siguiente campo), Escape cierra. */
  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (!isOpen || items.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlightedIndex((i) => (i + 1) % items.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlightedIndex((i) => (i - 1 + items.length) % items.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      handleSelect(items[highlightedIndex]);
    } else if (e.key === "Tab") {
      handleSelect(items[highlightedIndex]);
    } else if (e.key === "Escape") {
      setIsOpen(false);
    }
  }

  return (
    <div ref={containerRef} className="contacto-select relative flex w-full flex-col gap-1">
      {label && <label className="contacto-select-label text-sm text-ink-secondary">{label}</label>}
      <div className="flex items-center gap-1">
        <input
          className={`${filterInputClass} w-full ${inputClassName ?? ""}`}
          aria-label={ariaLabel ?? label}
          value={query}
          placeholder={placeholder}
          onFocus={() => setIsOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setIsOpen(true);
            if (value != null) {
              editandoSeleccion.current = true;
              onChange(null, null);
            }
          }}
          onKeyDown={handleKeyDown}
          role="combobox"
          aria-expanded={isOpen}
          aria-autocomplete="list"
          aria-controls={listboxId}
        />
        {value != null && (
          <button
            type="button"
            onClick={handleClear}
            className="inline-flex h-7 items-center rounded-md px-2.5 text-xs border border-border text-ink-secondary hover:text-ink-primary"
            title="Quitar selección"
          >
            ✕
          </button>
        )}
      </div>

      <Flotante ancla={containerRef} abierto={isOpen && query.length >= 2} anchoDelAncla maxAlto={256}
        className="min-w-[16rem] rounded-md border border-border bg-surface shadow-lg">
        <div id={listboxId} role="listbox">
          {isFetching && (
            <p className="px-3 py-2 text-sm text-ink-muted">Buscando…</p>
          )}
          {!isFetching && data && items.length === 0 && (
            <p className="px-3 py-2 text-sm text-ink-muted">Sin resultados.</p>
          )}
          {!isFetching &&
            items.map((c, i) => (
              <button
                key={c.idContacto}
                type="button"
                onClick={() => handleSelect(c)}
                onMouseEnter={() => setHighlightedIndex(i)}
                className={`flex w-full flex-col items-start gap-0.5 px-3 py-2 text-left text-sm ${
                  i === highlightedIndex ? "bg-surface-sunken" : "hover:bg-surface-sunken"
                }`}
              >
                <span className="text-ink-primary">{c.razonSocial}</span>
                <span className="text-xs text-ink-muted">
                  {c.tipoContacto ?? "—"}
                  {c.cuit ? ` · ${c.cuit}` : ""}
                </span>
              </button>
            ))}
        </div>
      </Flotante>
    </div>
  );
}
