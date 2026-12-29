/** Indicadores en una sola franja (Sergio 19/11/2026: los encabezados ocupaban demasiado y dejaban poco espacio de
 * trabajo). Cada indicador es etiqueta + valor + detalle en una línea; ~48 px de alto (29/12/2026: etiqueta arriba, importe sin cortar, detalle chico debajo). */
export type Indicador = { titulo: string; valor: React.ReactNode; pie?: React.ReactNode; aviso?: boolean; activo?: boolean; onClick?: () => void };

export function TiraIndicadores({ items, compacta = false }: { items: Indicador[]; compacta?: boolean }) {
  return (
    <div className={`${compacta ? "inline-flex" : "flex"} flex-wrap divide-x divide-border overflow-hidden rounded-lg border border-border bg-surface`}>
      {items.map((i) => {
        const contenido = (
          <>
            <span className="whitespace-nowrap text-xs text-ink-secondary">{i.titulo}</span>
            <span className="whitespace-nowrap font-data text-sm font-semibold text-ink-primary">{i.valor}</span>
            {i.pie && !compacta && <span className="truncate text-[11px] text-ink-muted">{i.pie}</span>}
          </>
        );
        const cls = `flex ${compacta ? "h-8 items-center px-2.5" : "min-w-0 flex-1 flex-col justify-center px-3 py-1.5"} ${compacta ? "gap-2" : "gap-0"} text-left ${i.aviso ? "bg-status-warning-bg/50" : ""} ${i.activo ? "ring-2 ring-inset ring-agro/50" : ""}`;
        return i.onClick
          ? <button key={i.titulo} type="button" title={typeof i.pie === "string" ? i.pie : undefined} onClick={i.onClick} className={`${cls} hover:bg-surface-sunken/60`}>{contenido}</button>
          : <div key={i.titulo} title={typeof i.pie === "string" ? i.pie : undefined} className={cls}>{contenido}</div>;
      })}
    </div>
  );
}
