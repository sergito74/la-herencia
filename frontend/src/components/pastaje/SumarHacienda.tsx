"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { NumberInput } from "@/components/ui/NumberInput";
import { formatFecha } from "@/lib/format";
import { categoriasHacienda, sumarHacienda, traspasablesCliente, type ContratoFicha, type TipoTarifa } from "@/services/pastajeApi";

import { btnPrimario, inputCls } from "./comunes";

/** Ingreso de hacienda a un contrato vigente en un solo paso: cabezas + tarifa (propone la vigente de la categoría). */
export function SumarHacienda({ contrato, onListo }: { contrato: ContratoFicha; onListo: (aviso: string | null) => void }) {
  const cache = useQueryClient();
  const cats = useQuery({ queryKey: ["pastaje-categorias"], queryFn: categoriasHacienda, staleTime: Infinity });
  const tras = useQuery({ queryKey: ["pastaje", "traspasables", contrato.idContacto], queryFn: () => traspasablesCliente(contrato.idContacto) });
  const [origen, setOrigen] = useState<number | null>(null);
  const ultima = (cat: number) => [...contrato.tarifas].reverse().find((t) => t.idTipoHacienda === cat);
  const base = contrato.tarifas[contrato.tarifas.length - 1];
  const [f, setF] = useState({
    fecha: "",
    idTipoHacienda: base?.idTipoHacienda ?? 3,
    cabezas: null as number | null,
    tipoTarifa: (base?.tipoTarifa ?? "kg_novillo") as TipoTarifa,
    valor: base ? Number(base.valor) : (5 as number | null),
    numeroDte: "",
  });
  const cambiarCategoria = (cat: number) => {
    const t = ultima(cat);
    setF((p) => ({ ...p, idTipoHacienda: cat, ...(t ? { tipoTarifa: t.tipoTarifa, valor: Number(t.valor) } : {}) }));
  };
  const guardar = useMutation({
    mutationFn: () =>
      sumarHacienda(contrato.id, { ...f, cabezas: f.cabezas ?? 0, valor: String(f.valor ?? 0), numeroDte: f.numeroDte || undefined, idDetalleVenta: origen ?? undefined }),
    onSuccess: (r) => {
      cache.invalidateQueries({ queryKey: ["pastaje"] });
      onListo(r.afectaLiquidado ? "La hacienda entra en un mes ya liquidado: la diferencia aparece en Condiciones y se resuelve con un ajuste (ND/NC)." : null);
    },
  });

  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
      {!!tras.data?.length && (
        <label className="block text-sm">
          Cambio de dueño (la hacienda ya estaba en el campo)
          <select
            className={inputCls}
            value={origen ?? ""}
            onChange={(e) => {
              const r = tras.data?.find((x) => x.idDetalleVenta === Number(e.target.value));
              setOrigen(r ? r.idDetalleVenta : null);
              if (r) {
                const t = ultima(r.idTipoHacienda);
                setF((p) => ({ ...p, fecha: r.fecha, idTipoHacienda: r.idTipoHacienda, cabezas: r.cabezas, ...(t ? { tipoTarifa: t.tipoTarifa, valor: Number(t.valor) } : {}) }));
              }
            }}
          >
            <option value="">No, llega al campo</option>
            {tras.data.map((r) => (
              <option key={r.idDetalleVenta} value={r.idDetalleVenta}>
                {formatFecha(r.fecha)} · {r.cabezas} {r.categoria} · comprobante {r.documento} de {r.vendedor}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="block text-sm">
        Fecha de ingreso
        <input type="date" required className={inputCls} value={f.fecha} onChange={(e) => setF({ ...f, fecha: e.target.value })} />
      </label>
      <div className="grid grid-cols-[1fr_7rem] gap-2">
        <label className="text-sm">
          Categoría
          <select className={inputCls} value={f.idTipoHacienda} onChange={(e) => cambiarCategoria(Number(e.target.value))}>
            {cats.data?.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
        </label>
        <label className="text-sm">
          Cabezas
          <NumberInput className={inputCls} value={f.cabezas} maxDecimales={0} onChange={(v) => setF({ ...f, cabezas: v })} required />
        </label>
      </div>
      <div className="grid grid-cols-[1fr_7rem] gap-2">
        <label className="text-sm">
          Tarifa
          <select className={inputCls} value={f.tipoTarifa} onChange={(e) => setF({ ...f, tipoTarifa: e.target.value as TipoTarifa })}>
            <option value="kg_novillo">kg de novillo / cab / mes (INMAG)</option>
            <option value="fijo_ars">$ fijo / cab / mes</option>
            <option value="fijo_usd">us$ fijo / cab / mes</option>
          </select>
        </label>
        <label className="text-sm">
          Valor
          <NumberInput className={inputCls} value={f.valor} maxDecimales={4} onChange={(v) => setF({ ...f, valor: v })} required />
        </label>
      </div>
      <label className="block text-sm">
        Número de DTe (opcional)
        <input className={inputCls} maxLength={40} value={f.numeroDte} onChange={(e) => setF({ ...f, numeroDte: e.target.value })} />
      </label>
      {guardar.error && <p role="alert" className="text-sm text-status-danger">{(guardar.error as Error).message}</p>}
      <button className={btnPrimario} disabled={!f.fecha || !f.cabezas || !f.valor || guardar.isPending}>
        {guardar.isPending ? "Guardando…" : origen ? "Registrar cambio de dueño" : "Sumar hacienda"}
      </button>
    </form>
  );
}
