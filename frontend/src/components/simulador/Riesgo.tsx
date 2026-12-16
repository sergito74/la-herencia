"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { MoneyInput } from "@/components/ui/MoneyInput";
import { NumberInput } from "@/components/ui/NumberInput";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda, formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  guardarEvento, guardarPoliza, quitarEvento, quitarPoliza, riesgoEscenario,
  type EventoRiesgoNuevo, type PolizaNueva, type RiesgoEscenario, type TipoEvento,
} from "@/services/simuladorApi";

const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const thL = "whitespace-nowrap border-b border-border px-3 py-2 text-left font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
const TIPOS: Record<TipoEvento, string> = { granizo: "Granizo", sequia: "Sequía", inundacion: "Inundación" };
const PAGOS = { contado: "Contado", cosecha: "A cosecha", canje: "Canje" } as const;
const mensaje = (e: unknown, def: string) => (e instanceof ApiError && e.status === 422 ? e.message : def);
const pct = (v: number) => `${formatNumero(v, { max: 1 })} %`;

function Campo({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-sm"><span className="mb-1 block text-xs font-medium text-ink-secondary">{label}</span>{children}</label>;
}

/** Granizo, sequía e inundación como eventos del escenario, y el seguro de granizo por póliza. */
export function Riesgo({ idEsc, esBase, puedeEditar, onCambio }: { idEsc: number; esBase: boolean; puedeEditar: boolean; onCambio: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["simulador-riesgo", idEsc], queryFn: () => riesgoEscenario(idEsc) });
  const listo = () => { qc.invalidateQueries({ queryKey: ["simulador-riesgo"] }); onCambio(); };
  const [ev, setEv] = useState<{ id?: number; d: EventoRiesgoNuevo } | null>(null);
  const [pol, setPol] = useState<{ id?: number; d: PolizaNueva } | null>(null);
  const gEv = useMutation({ mutationFn: (x: NonNullable<typeof ev>) => guardarEvento(idEsc, x.d, x.id), onSuccess: () => { setEv(null); listo(); } });
  const gPol = useMutation({ mutationFn: (x: NonNullable<typeof pol>) => guardarPoliza(idEsc, x.d, x.id), onSuccess: () => { setPol(null); listo(); } });
  const qEv = useMutation({ mutationFn: (id: number) => quitarEvento(idEsc, id), onSuccess: listo });
  const qPol = useMutation({ mutationFn: (id: number) => quitarPoliza(idEsc, id), onSuccess: listo });

  if (q.isLoading) return <LoadingState rows={4} />;
  if (q.isError || !q.data) return <ErrorState message="No se pudo cargar el riesgo." onRetry={() => q.refetch()} />;
  const r: RiesgoEscenario = q.data;
  const nombreLote = (amb: string) => { const id = amb.split("=")[1]; return r.lotes.find((l) => l.id === id)?.nombre ?? "Lote"; };
  const nombreCultivo = (id: string) => r.cultivos.find((c) => c.id === id)?.nombre ?? id;
  const lotesTexto = (csv: string) => (csv ? csv.split(",").map((id) => r.lotes.find((l) => l.id === id)?.nombre ?? id).join(", ") : "Todos los lotes");
  const editable = puedeEditar && !esBase;
  const nuevoEv = (): EventoRiesgoNuevo => ({ tipo: "granizo", campania: r.campanias[0], fecha: null, ambito: r.lotes[0] ? `lote=${r.lotes[0].id}` : "", porcentaje: 30, detalle: {} });
  const nuevaPol = (): PolizaNueva => ({ campania: r.campanias[0], cultivo: r.cultivos[0]?.id ?? "", lotes: "", sumaHaUsd: null, tasaPct: 0, franquiciaPct: 0, formaPago: "cosecha", fechaPago: null, dias: 45, tipoFranquicia: "deducible", inicioCobertura: null, recargoPct: 0, canjeTHa: null });
  const lotesDe = (camp: string, cultivo?: string) => r.lotes.filter((l) => l.cultivos[camp] && (!cultivo || l.cultivos[camp] === cultivo));

  return (
    <div className="space-y-6">
      {esBase && <p className="text-sm text-ink-secondary">El Base no tiene eventos de riesgo. Para simular un granizo, una sequía o una inundación, creá un escenario desde el Base.</p>}

      <section>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Eventos</h2>
          {editable && <Button size="sm" variant="secondary" onClick={() => setEv({ d: nuevoEv() })}>Nuevo evento</Button>}
        </div>
        {!r.eventos.length ? <p className="text-sm text-ink-secondary">Sin eventos: la cosecha y la hacienda salen como en los parámetros.</p> : (
          <div className="overflow-auto rounded border border-border">
            <table className="min-w-full text-sm">
              <thead className="bg-surface-sunken"><tr>
                <th scope="col" className={thL}>Evento</th><th scope="col" className={thL}>Campaña</th><th scope="col" className={thL}>Dónde</th>
                <th scope="col" className={th}>Efecto</th><th scope="col" className={th}>Fecha</th>
                {editable && <th scope="col" className={th}><span className="sr-only">Acción</span></th>}
              </tr></thead>
              <tbody>
                {r.eventos.map((e) => (
                  <tr key={e.id} className="border-b border-border last:border-0">
                    <th scope="row" className="px-3 py-1 text-left font-normal">{TIPOS[e.tipo]}{!e.propio && <span className="ml-2 text-xs text-ink-secondary">(viene del escenario del que sale)</span>}</th>
                    <td className="px-3 py-1">{e.campania}</td>
                    <td className="px-3 py-1">{e.ambito ? nombreLote(e.ambito) : "Todo el campo"}</td>
                    <td className={td}>
                      {e.tipo === "granizo" && `${pct(e.porcentaje)} de daño`}
                      {e.tipo === "sequia" && `${pct(e.porcentaje)} menos de rinde${e.detalle.pasto ? `, ${pct(e.detalle.pasto)} menos de kilos de hacienda` : ""}`}
                      {e.tipo === "inundacion" && `${pct(e.porcentaje)} sin sembrar${e.detalle.gastado ? `, ${pct(e.detalle.gastado)} del costo ya gastado` : ""}`}
                    </td>
                    <td className={td}>{e.fecha ? formatFecha(e.fecha) : "—"}</td>
                    {editable && (
                      <td className="space-x-2 px-3 py-1 text-right">{e.propio && <>
                        <Button size="sm" variant="ghost" onClick={() => setEv({ id: e.id, d: { tipo: e.tipo, campania: e.campania, fecha: e.fecha?.slice(0, 10) ?? null, ambito: e.ambito, porcentaje: e.porcentaje, detalle: e.detalle } })}>Editar</Button>
                        <Button size="sm" variant="danger" disabled={qEv.isPending} onClick={() => qEv.mutate(e.id)}>Quitar</Button>
                      </>}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {(qEv.isError || qPol.isError) && <p className="mt-2 text-sm text-status-danger">{mensaje(qEv.error ?? qPol.error, "No se pudo quitar.")}</p>}
      </section>

      <section>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Seguro de granizo</h2>
          {editable && <Button size="sm" variant="secondary" onClick={() => setPol({ d: nuevaPol() })}>Nueva póliza</Button>}
        </div>
        {!r.polizas.length ? <p className="text-sm text-ink-secondary">Sin pólizas: un granizo no tiene indemnización.</p> : (
          <div className="overflow-auto rounded border border-border">
            <table className="min-w-full text-sm">
              <thead className="bg-surface-sunken"><tr>
                <th scope="col" className={thL}>Cultivo</th><th scope="col" className={thL}>Lotes</th>
                <th scope="col" className={th}>Suma por ha</th><th scope="col" className={th}>Prima</th><th scope="col" className={th}>Franquicia</th>
                <th scope="col" className={th}>Pago</th><th scope="col" className={th}>Cobro</th>
                {editable && <th scope="col" className={th}><span className="sr-only">Acción</span></th>}
              </tr></thead>
              <tbody>
                {r.polizas.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0">
                    <th scope="row" className="px-3 py-1 text-left font-normal">{nombreCultivo(p.cultivo)} {p.campania}{!p.propio && <span className="ml-2 text-xs text-ink-secondary">(viene del escenario del que sale)</span>}</th>
                    <td className="px-3 py-1">{lotesTexto(p.lotes)}</td>
                    <td className={td}>{p.sumaHaUsd ? formatMoneda(p.sumaHaUsd, "Dolares") : "Costo del cultivo"}</td>
                    <td className={td}>{pct(p.tasaPct)}</td>
                    <td className={td}>{pct(p.franquiciaPct)}{p.tipoFranquicia === "no_deducible" ? " no deducible" : ""}</td>
                    <td className={td}>{PAGOS[p.formaPago]}{p.formaPago === "contado" && p.fechaPago ? ` el ${formatFecha(p.fechaPago)}` : ""}</td>
                    <td className={td}>{p.dias} días después del granizo</td>
                    {editable && (
                      <td className="space-x-2 px-3 py-1 text-right">{p.propio && <>
                        <Button size="sm" variant="ghost" onClick={() => setPol({ id: p.id, d: { campania: p.campania, cultivo: p.cultivo, lotes: p.lotes, sumaHaUsd: p.sumaHaUsd, tasaPct: p.tasaPct, franquiciaPct: p.franquiciaPct, formaPago: p.formaPago, fechaPago: p.fechaPago?.slice(0, 10) ?? null, dias: p.dias, tipoFranquicia: p.tipoFranquicia, inicioCobertura: p.inicioCobertura?.slice(0, 10) ?? null, recargoPct: p.recargoPct, canjeTHa: p.canjeTHa } })}>Editar</Button>
                        <Button size="sm" variant="danger" disabled={qPol.isPending} onClick={() => qPol.mutate(p.id)}>Quitar</Button>
                      </>}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-1 text-xs text-ink-secondary">
          La indemnización es la suma por ha × las ha del lote × (daño − franquicia) y repone el costo, no la cosecha perdida. Sin suma cargada se usa el costo por ha del cultivo, como en el informe a la aseguradora. De la prima se cuenta solo lo que supera al seguro que ya trae el costo por ha. La tasa es la que cotice la aseguradora. La sequía y la inundación no tienen seguro.
        </p>
      </section>

      <SideDrawer open={ev !== null} onClose={() => { setEv(null); gEv.reset(); }} maxWidthClass="max-w-md" title={ev?.id ? "Editar evento" : "Nuevo evento"}>
        {ev && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); gEv.mutate(ev); }}>
            <div className="grid grid-cols-2 gap-3">
              <Campo label="Evento">
                <select className={inputCls} value={ev.d.tipo} onChange={(e) => setEv({ ...ev, d: { ...ev.d, tipo: e.target.value as TipoEvento, detalle: {} } })}>
                  {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Campo>
              <Campo label="Campaña">
                <select className={inputCls} value={ev.d.campania} onChange={(e) => setEv({ ...ev, d: { ...ev.d, campania: e.target.value } })}>
                  {r.campanias.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </Campo>
            </div>
            {ev.d.tipo !== "sequia" && (
              <Campo label="Lote">
                <select className={inputCls} value={ev.d.ambito} onChange={(e) => setEv({ ...ev, d: { ...ev.d, ambito: e.target.value } })}>
                  <option value="">Todos los lotes</option>
                  {lotesDe(ev.d.campania).map((l) => <option key={l.id} value={`lote=${l.id}`}>{l.nombre} · {nombreCultivo(l.cultivos[ev.d.campania])}</option>)}
                </select>
              </Campo>
            )}
            <div className="grid grid-cols-2 gap-3">
              <Campo label={ev.d.tipo === "granizo" ? "Daño (%)" : ev.d.tipo === "sequia" ? "Menos rinde (%)" : "Sin sembrar (%)"}>
                <NumberInput value={ev.d.porcentaje} maxDecimales={1} className={inputCls} onChange={(v) => setEv({ ...ev, d: { ...ev.d, porcentaje: v ?? 0 } })} />
              </Campo>
              {ev.d.tipo === "sequia" && (
                <Campo label="Menos kilos de hacienda (%)">
                  <NumberInput value={ev.d.detalle.pasto ?? 0} maxDecimales={1} className={inputCls} onChange={(v) => setEv({ ...ev, d: { ...ev.d, detalle: { pasto: v ?? 0 } } })} />
                </Campo>
              )}
              {ev.d.tipo === "inundacion" && (
                <Campo label="Costo ya gastado (%)">
                  <NumberInput value={ev.d.detalle.gastado ?? 0} maxDecimales={1} className={inputCls} onChange={(v) => setEv({ ...ev, d: { ...ev.d, detalle: { gastado: v ?? 0 } } })} />
                </Campo>
              )}
              {ev.d.tipo === "granizo" && (
                <Campo label="Fecha">
                  <input type="date" className={inputCls} required value={ev.d.fecha ?? ""} onChange={(e) => setEv({ ...ev, d: { ...ev.d, fecha: e.target.value || null } })} />
                </Campo>
              )}
            </div>
            {gEv.isError && <p className="text-sm text-status-danger">{mensaje(gEv.error, "No se pudo guardar.")}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setEv(null)}>Cancelar</Button>
              <Button type="submit" variant="primary" disabled={gEv.isPending}>{gEv.isPending ? "Guardando…" : "Guardar"}</Button>
            </div>
          </form>
        )}
      </SideDrawer>

      <SideDrawer open={pol !== null} onClose={() => { setPol(null); gPol.reset(); }} maxWidthClass="max-w-md" title={pol?.id ? "Editar póliza" : "Nueva póliza de granizo"}>
        {pol && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); gPol.mutate(pol); }}>
            <div className="grid grid-cols-2 gap-3">
              <Campo label="Campaña">
                <select className={inputCls} value={pol.d.campania} onChange={(e) => setPol({ ...pol, d: { ...pol.d, campania: e.target.value, lotes: "" } })}>
                  {r.campanias.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </Campo>
              <Campo label="Cultivo">
                <select className={inputCls} value={pol.d.cultivo} onChange={(e) => setPol({ ...pol, d: { ...pol.d, cultivo: e.target.value, lotes: "" } })}>
                  {r.cultivos.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                </select>
              </Campo>
            </div>
            <fieldset className="text-sm">
              <legend className="mb-1 text-xs font-medium text-ink-secondary">Lotes asegurados (sin marcar: todos los del cultivo)</legend>
              <div className="grid grid-cols-2 gap-1">
                {lotesDe(pol.d.campania, pol.d.cultivo).map((l) => {
                  const sel = pol.d.lotes ? pol.d.lotes.split(",") : [];
                  return (
                    <label key={l.id} className="flex items-center gap-2">
                      <input type="checkbox" checked={sel.includes(l.id)}
                        onChange={() => setPol({ ...pol, d: { ...pol.d, lotes: (sel.includes(l.id) ? sel.filter((x) => x !== l.id) : [...sel, l.id]).join(",") } })} />
                      {l.nombre}
                    </label>
                  );
                })}
              </div>
            </fieldset>
            <div className="grid grid-cols-2 gap-3">
              <Campo label="Suma por ha (us$, opcional)">
                <MoneyInput moneda="Dolares" value={pol.d.sumaHaUsd ?? 0} className={inputCls} onChange={(v) => setPol({ ...pol, d: { ...pol.d, sumaHaUsd: v || null } })} />
              </Campo>
              <Campo label="Prima (% de la suma)">
                <NumberInput value={pol.d.tasaPct} maxDecimales={2} className={inputCls} onChange={(v) => setPol({ ...pol, d: { ...pol.d, tasaPct: v ?? 0 } })} />
              </Campo>
              <Campo label="Franquicia (%)">
                <NumberInput value={pol.d.franquiciaPct} maxDecimales={1} className={inputCls} onChange={(v) => setPol({ ...pol, d: { ...pol.d, franquiciaPct: v ?? 0 } })} />
              </Campo>
              <Campo label="Tipo de franquicia">
                <select className={inputCls} value={pol.d.tipoFranquicia} onChange={(e) => setPol({ ...pol, d: { ...pol.d, tipoFranquicia: e.target.value as PolizaNueva["tipoFranquicia"] } })}>
                  <option value="deducible">Deducible (se descuenta del daño)</option>
                  <option value="no_deducible">No deducible (superada, paga todo)</option>
                </select>
              </Campo>
              <Campo label="Cubre desde (opcional)">
                <input type="date" className={inputCls} value={pol.d.inicioCobertura ?? ""} onChange={(e) => setPol({ ...pol, d: { ...pol.d, inicioCobertura: e.target.value || null } })} />
              </Campo>
              <Campo label="Días hasta el cobro">
                <NumberInput value={pol.d.dias} maxDecimales={0} className={inputCls} onChange={(v) => setPol({ ...pol, d: { ...pol.d, dias: v ?? 45 } })} />
              </Campo>
              <Campo label="Forma de pago">
                <select className={inputCls} value={pol.d.formaPago} onChange={(e) => setPol({ ...pol, d: { ...pol.d, formaPago: e.target.value as PolizaNueva["formaPago"] } })}>
                  {Object.entries(PAGOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Campo>
              {pol.d.formaPago === "contado" && (
                <Campo label="Fecha de pago">
                  <input type="date" className={inputCls} required value={pol.d.fechaPago ?? ""} onChange={(e) => setPol({ ...pol, d: { ...pol.d, fechaPago: e.target.value || null } })} />
                </Campo>
              )}
              {pol.d.formaPago === "cosecha" && (
                <Campo label="Recargo por pagar a cosecha (%)">
                  <NumberInput value={pol.d.recargoPct} maxDecimales={2} className={inputCls} onChange={(v) => setPol({ ...pol, d: { ...pol.d, recargoPct: v ?? 0 } })} />
                </Campo>
              )}
              {pol.d.formaPago === "canje" && (
                <Campo label="Canje (t por ha)">
                  <NumberInput value={pol.d.canjeTHa} maxDecimales={3} className={inputCls} onChange={(v) => setPol({ ...pol, d: { ...pol.d, canjeTHa: v ?? null } })} />
                </Campo>
              )}
            </div>
            <p className="text-xs text-ink-secondary">A cosecha y en canje, la prima se paga en el mes de venta del cultivo; en canje, son las toneladas por ha al precio del cultivo.</p>
            {gPol.isError && <p className="text-sm text-status-danger">{mensaje(gPol.error, "No se pudo guardar.")}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setPol(null)}>Cancelar</Button>
              <Button type="submit" variant="primary" disabled={gPol.isPending || pol.d.tasaPct <= 0}>{gPol.isPending ? "Guardando…" : "Guardar"}</Button>
            </div>
          </form>
        )}
      </SideDrawer>
    </div>
  );
}
