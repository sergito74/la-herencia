/** Indicadores en una sola franja (Sergio 19/11/2026: los encabezados ocupaban demasiado y dejaban poco espacio de
 * trabajo). Cada indicador: etiqueta y detalle en la primera línea, importe sin cortar debajo; ~42 px de alto (29/12/2026). */
export type Indicador = { titulo: string; valor: React.ReactNode; pie?: React.ReactNode; aviso?: boolean; activo?: boolean; onClick?: () => void };

/** ajustar: cada indicador toma el ancho de su contenido y la tira pasa a otra fila si no entra (importes largos). */
export function TiraIndicadores({ items, compacta = false, ajustar = false }: { items: Indicador[]; compacta?: boolean; ajustar?: boolean }) {
  return (
    <div className={`${compacta ? "inline-flex" : "flex"} flex-wrap divide-x divide-border overflow-hidden rounded-lg border border-border bg-surface`}>
      {items.map((i) => {
        const contenido = (
          <>
            {compacta ? <span className="whitespace-nowrap text-xs text-ink-secondary">{i.titulo}</span> : (
              <span className="flex min-w-0 items-baseline gap-1.5 text-xs">
                <span className="whitespace-nowrap text-ink-secondary">{i.titulo}</span>
                {i.pie && <span className="truncate text-[11px] text-ink-muted">{i.pie}</span>}
              </span>
            )}
            <span className="whitespace-nowrap font-data text-sm font-semibold leading-5 text-ink-primary">{i.valor}</span>
          </>
        );
        const cls = `flex ${compacta ? "h-8 items-center px-2.5" : `${ajustar ? "-mb-px flex-auto border-b border-border" : "min-w-0 flex-1"} flex-col justify-center px-3 py-1`} ${compacta ? "gap-2" : "gap-0"} text-left ${i.aviso ? "bg-status-warning-bg/50" : ""} ${i.activo ? "ring-2 ring-inset ring-agro/50" : ""}`;
        return i.onClick
          ? <button key={i.titulo} type="button" title={typeof i.pie === "string" ? i.pie : undefined} onClick={i.onClick} className={`${cls} hover:bg-surface-sunken/60`}>{contenido}</button>
          : <div key={i.titulo} title={typeof i.pie === "string" ? i.pie : undefined} className={cls}>{contenido}</div>;
      })}
    </div>
  );
}
