"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { MoneyInput } from "@/components/ui/MoneyInput";
import { NumberInput } from "@/components/ui/NumberInput";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import { guardarInversion, inversionesEscenario, quitarInversion, type InversionNueva } from "@/services/simuladorApi";

const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const thL = "whitespace-nowrap border-b border-border px-3 py-2 text-left font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
const fmt = (m: "ARS" | "USD") => (m === "USD" ? "Dolares" : "Pesos");
const mensaje = (e: unknown, def: string) => (e instanceof ApiError && e.status === 422 ? e.message : def);

function Campo({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-sm"><span className="mb-1 block text-xs font-medium text-ink-secondary">{label}</span>{children}</label>;
}

/** Inversiones y compras grandes del escenario, una por una, con su forma de pago. */
export function Inversiones({ idEsc, esBase, puedeEditar, onCambio }: { idEsc: number; esBase: boolean; puedeEditar: boolean; onCambio: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["simulador-inversiones", idEsc], queryFn: () => inversionesEscenario(idEsc) });
  const listo = () => { qc.invalidateQueries({ queryKey: ["simulador-inversiones"] }); onCambio(); };
  const [form, setForm] = useState<{ id?: number; d: InversionNueva } | null>(null);
  const guardar = useMutation({ mutationFn: (x: NonNullable<typeof form>) => guardarInversion(idEsc, x.d, x.id), onSuccess: () => { setForm(null); listo(); } });
  const quitar = useMutation({ mutationFn: (id: number) => quitarInversion(idEsc, id), onSuccess: listo });

  if (q.isLoading) return <LoadingState rows={4} />;
  if (q.isError || !q.data) return <ErrorState message="No se pudieron cargar las inversiones." onRetry={() => q.refetch()} />;
  const r = q.data;
  const editable = puedeEditar && !esBase;
  const vacia = (): InversionNueva => ({ descripcion: "", actividad: "agricultura", fecha: new Date().toISOString().slice(0, 10), moneda: "USD", importe: 0, forma: "contado", cuotas: null, anticipoPct: null });
  const totalExcluidas = r.excluidas.reduce((a, x) => a + x.ars, 0);

  return (
    <div className="space-y-3">
      {esBase && <NotaLinea>{"El Base no tiene inversiones. Para simular una compra grande, creá un escenario desde el Base."}</NotaLinea>}
      <section>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Inversiones y compras grandes</h2>
          {editable && <Button size="sm" variant="secondary" onClick={() => setForm({ d: vacia() })}>Nueva compra</Button>}
        </div>
        {!r.inversiones.length ? <p className="text-sm text-ink-secondary">Sin compras grandes en este escenario.</p> : (
          <div className="overflow-auto rounded border border-border">
            <table className="min-w-full text-sm">
              <thead className="bg-surface-sunken"><tr>
                <th scope="col" className={thL}>Compra</th><th scope="col" className={thL}>Actividad</th><th scope="col" className={th}>Importe</th>
                <th scope="col" className={thL}>Forma de pago</th><th scope="col" className={thL}>Pagos</th>
                {editable && <th scope="col" className={th}><span className="sr-only">Acción</span></th>}
              </tr></thead>
              <tbody>
                {r.inversiones.map((i) => (
                  <tr key={i.id} className="border-b border-border align-top last:border-0">
                    <th scope="row" className="px-3 py-1 text-left font-normal">{i.descripcion}{!i.propio && <span className="ml-2 text-xs text-ink-secondary">(viene del escenario del que sale)</span>}</th>
                    <td className="px-3 py-1">{r.actividades[i.actividad]}</td>
                    <td className={td}>{formatMoneda(i.importe, fmt(i.moneda))}</td>
                    <td className="px-3 py-1">{r.formas[i.forma]}</td>
                    <td className="px-3 py-1 text-xs text-ink-secondary">
                      {i.pagos.length <= 3 ? i.pagos.map((p) => `${formatFecha(p.fecha)}: ${formatMoneda(p.importe, fmt(i.moneda))}`).join(" · ")
                        : `${i.pagos.length} pagos del ${formatFecha(i.pagos[0].fecha)} al ${formatFecha(i.pagos[i.pagos.length - 1].fecha)}`}
                    </td>
                    {editable && (
                      <td className="space-x-2 px-3 py-1 text-right">{i.propio && <>
                        <Button size="sm" variant="ghost" onClick={() => setForm({ id: i.id, d: { descripcion: i.descripcion, actividad: i.actividad, fecha: String(i.fecha).slice(0, 10), moneda: i.moneda, importe: i.importe, forma: i.forma, cuotas: i.cuotas, anticipoPct: i.anticipoPct } })}>Editar</Button>
                        <Button size="sm" variant="danger" disabled={quitar.isPending} onClick={() => quitar.mutate(i.id)}>Quitar</Button>
                      </>}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {quitar.isError && <p className="mt-2 text-sm text-status-danger">{mensaje(quitar.error, "No se pudo quitar.")}</p>}
      </section>

      <section>
        <h2 className="mb-1 text-sm font-semibold">Fuera del promedio de gastos</h2>
        <p className="mb-2 text-sm text-ink-secondary">
          Las compras de bienes de uso y de hacienda de los últimos 12 meses no se repiten en la proyección: cada escenario carga las suyas.
          {r.excluidas.length > 0 && ` Se dejaron afuera ${r.excluidas.length} pagos por ${formatMoneda(totalExcluidas, "Pesos")}.`}
        </p>
        {r.excluidas.length > 0 && (
          <div className="overflow-auto rounded border border-border">
            <table className="min-w-full text-sm">
              <thead className="bg-surface-sunken"><tr>
                <th scope="col" className={thL}>Fecha</th><th scope="col" className={thL}>Rubro</th><th scope="col" className={thL}>A quién</th><th scope="col" className={th}>Importe</th>
              </tr></thead>
              <tbody>
                {r.excluidas.map((x, k) => (
                  <tr key={k} className="border-b border-border last:border-0">
                    <td className="px-3 py-1">{formatFecha(x.fecha)}</td><td className="px-3 py-1">{x.rubro}</td>
                    <td className="px-3 py-1">{x.contacto ?? "—"}</td><td className={td}>{formatMoneda(x.ars, "Pesos")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <SideDrawer open={form !== null} onClose={() => { setForm(null); guardar.reset(); }} maxWidthClass="max-w-md" title={form?.id ? "Editar compra" : "Nueva compra grande"}>
        {form && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); guardar.mutate(form); }}>
            <Campo label="Qué se compra">
              <input className={inputCls} value={form.d.descripcion} maxLength={120} required onChange={(e) => setForm({ ...form, d: { ...form.d, descripcion: e.target.value } })} />
            </Campo>
            <div className="grid grid-cols-2 gap-3">
              <Campo label="Actividad">
                <select className={inputCls} value={form.d.actividad} onChange={(e) => setForm({ ...form, d: { ...form.d, actividad: e.target.value as InversionNueva["actividad"] } })}>
                  {Object.entries(r.actividades).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Campo>
              <Campo label="Fecha (o primer pago)">
                <input type="date" className={inputCls} required value={form.d.fecha} onChange={(e) => setForm({ ...form, d: { ...form.d, fecha: e.target.value } })} />
              </Campo>
              <Campo label="Moneda">
                <select className={inputCls} value={form.d.moneda} onChange={(e) => setForm({ ...form, d: { ...form.d, moneda: e.target.value as "ARS" | "USD" } })}>
                  <option value="USD">Dólares</option><option value="ARS">Pesos</option>
                </select>
              </Campo>
              <Campo label="Importe total">
                <MoneyInput moneda={fmt(form.d.moneda)} value={form.d.importe} className={inputCls} onChange={(v) => setForm({ ...form, d: { ...form.d, importe: v } })} />
              </Campo>
              <Campo label="Forma de pago">
                <select className={inputCls} value={form.d.forma}
                  onChange={(e) => { const f = e.target.value as InversionNueva["forma"]; setForm({ ...form, d: { ...form.d, forma: f, cuotas: f === "contado" ? null : form.d.cuotas ?? 6, anticipoPct: f === "anticipo" ? form.d.anticipoPct ?? 30 : null } }); }}>
                  {Object.entries(r.formas).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Campo>
              {form.d.forma !== "contado" && (
                <Campo label="Cuotas mensuales">
                  <NumberInput value={form.d.cuotas} maxDecimales={0} className={inputCls} onChange={(v) => setForm({ ...form, d: { ...form.d, cuotas: v } })} />
                </Campo>
              )}
              {form.d.forma === "anticipo" && (
                <Campo label="Anticipo (%)">
                  <NumberInput value={form.d.anticipoPct} maxDecimales={1} className={inputCls} onChange={(v) => setForm({ ...form, d: { ...form.d, anticipoPct: v } })} />
                </Campo>
              )}
            </div>
            <p className="text-xs text-ink-secondary">En pesos, el importe es el que se va a pagar en cada fecha, sin ajuste por inflación.</p>
            {guardar.isError && <p className="text-sm text-status-danger">{mensaje(guardar.error, "No se pudo guardar.")}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Cancelar</Button>
              <Button type="submit" variant="primary" disabled={guardar.isPending || !form.d.descripcion.trim() || form.d.importe <= 0}>{guardar.isPending ? "Guardando…" : "Guardar"}</Button>
            </div>
          </form>
        )}
      </SideDrawer>
    </div>
  );
}
