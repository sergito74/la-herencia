"use client";

import Link from "next/link";

import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { formatFecha, formatMoneda } from "@/lib/format";
import type { Supuesto } from "@/services/simuladorApi";

import { textoValor } from "./PlanillaParametros";

/** Lista de datos que faltan: parámetros sin fuente y deudas sin fecha o importe firme. */
export function Supuestos({ items, onIrATema }: { items: Supuesto[]; onIrATema: (tema: string) => void }) {
  if (!items.length) return <EmptyState icono="ok" message="No hay supuestos a completar." />;
  return (
    <ul className="divide-y divide-border rounded border border-border">
      {items.map((s, i) => (
        <li key={i} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
          <div>
            <div className="flex items-center gap-2 font-medium">
              <StatusBadge label="A completar" tone="warning" icono />
              {s.etiqueta}{s.ambitoTexto ? ` · ${s.ambitoTexto}` : ""}
            </div>
            <div className="mt-0.5 text-xs text-ink-secondary">
              {s.tipo === "parametro"
                ? `Se usa por ahora ${textoValor({ valor: s.valor, unidad: s.unidad })} ${s.unidad.replace("US$", "us$")}${s.nota ? ` · ${s.nota}` : ""}`
                : `${s.valor !== null ? formatMoneda(s.valor, s.unidad === "USD" ? "Dolares" : "Pesos") : ""}${s.fecha ? ` · pago estimado ${formatFecha(s.fecha)}` : ""}`}
            </div>
          </div>
          {s.tipo === "parametro" && s.tema
            ? <Button size="sm" variant="secondary" onClick={() => onIrATema(s.tema!)}>Completar</Button>
            : s.href ? <Link href={s.href} className="text-xs font-medium text-finance hover:underline">Ver documento</Link> : <span className="text-xs text-ink-secondary">{s.ambitoTexto}</span>}
        </li>
      ))}
    </ul>
  );
}
