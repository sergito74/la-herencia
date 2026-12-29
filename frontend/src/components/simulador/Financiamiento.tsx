"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { MoneyInput } from "@/components/ui/MoneyInput";
import { NumberInput } from "@/components/ui/NumberInput";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda, formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  aplicarPalanca, bajaLinea, crearLinea, financiamientoSimulacion, listarLineas, modificarLinea, quitarPalanca,
  type Amortizacion, type LineaCredito, type LineaCreditoNueva, type OpcionFinanciamiento, type TipoLinea,
} from "@/services/simuladorApi";

const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const thL = "whitespace-nowrap border-b border-border px-3 py-2 text-left font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
const fmtMon = (m: "ARS" | "USD") => (m === "USD" ? "Dolares" : "Pesos");
const mensaje = (e: unknown, def: string) => (e instanceof ApiError && e.status === 422 ? e.message : def);
const VACIA: LineaCreditoNueva = { tipo: "prestamo", entidad: "", moneda: "ARS", tope: 0, usado: 0, tasaAnual: 0, plazoDias: 180, vigenciaHasta: null, recargoPct: 0, comisionPct: 0, amortizacion: "vencimiento" };

/** Cómo cubrir el quiebre: formas sugeridas dentro de las líneas reales, las ya aplicadas en el escenario y las líneas. */
export function Financiamiento({ idSim, idEsc, esBase, puedeEditar, onCambio }: {
  idSim: number; idEsc: number; esBase: boolean; puedeEditar: boolean; onCambio: () => void;
}) {
  const qc = useQueryClient();
  const fin = useQuery({ queryKey: ["simulador-financiamiento", idSim], queryFn: () => financiamientoSimulacion(idSim) });
  const lin = useQuery({ queryKey: ["simulador-lineas"], queryFn: listarLineas });
  const refrescar = () => { qc.invalidateQueries({ queryKey: ["simulador-financiamiento"] }); qc.invalidateQueries({ queryKey: ["simulador-lineas"] }); };

  const [aplicando, setAplicando] = useState<{ op: OpcionFinanciamiento; montoUsd: number; fecha: string } | null>(null);
  const [linea, setLinea] = useState<{ id: number | null; datos: LineaCreditoNueva; baja?: boolean } | null>(null);

  const aplicar = useMutation({
    mutationFn: (a: NonNullable<typeof aplicando>) => aplicarPalanca(idEsc, { idLinea: a.op.idLinea, fecha: a.fecha, montoUsd: a.montoUsd }),
    onSuccess: () => { setAplicando(null); refrescar(); onCambio(); },
  });
  const quitar = useMutation({ mutationFn: (id: number) => quitarPalanca(idEsc, id), onSuccess: () => { refrescar(); onCambio(); } });
  const guardarLinea = useMutation({
    mutationFn: async (l: NonNullable<typeof linea>) => { await (l.baja ? bajaLinea(l.id!) : l.id ? modificarLinea(l.id, l.datos) : crearLinea(l.datos)); },
    onSuccess: () => { setLinea(null); refrescar(); },
  });

  const f = fin.data;
  const tipos = lin.data?.tipos;
  const sinLineas = lin.data && !lin.data.lineas.length;

  return (
    <div className="space-y-3">
      <section>
        <h2 className="mb-2 text-sm font-semibold">Cómo cubrir el quiebre</h2>
        {fin.isLoading && <LoadingState rows={4} />}
        {fin.isError && <ErrorState message="No se pudo cargar el financiamiento." onRetry={() => fin.refetch()} />}
        {f && !f.fecha && <EmptyState message="Con esta simulación la caja no baja del colchón." />}
        {f && f.fecha && (
          <>
            <p className="mb-2 text-sm">
              Para no bajar del colchón hacen falta <span className="font-medium">{formatMoneda(f.necesidadUsd, "Dolares")}</span> desde el {formatFecha(f.fecha)}.
              {" "}{f.recupera ? `La caja vuelve al colchón el ${formatFecha(f.recupera)}: primero van` : "La caja no vuelve al colchón en el plazo simulado: primero van"} las formas que vencen después, de la más barata a la más cara por su costo anual en dólares con el tipo de cambio de este escenario.
            </p>
            {sinLineas && <EmptyState message="No hay líneas de crédito cargadas, así que no se sugiere financiamiento." detalle="Cargá las líneas reales más abajo." />}
            {f.opciones.length > 0 && (
              <div className="overflow-auto rounded border border-border">
                <table className="min-w-full text-sm">
                  <thead className="bg-surface-sunken">
                    <tr>
                      <th scope="col" className={thL}>Forma</th>
                      <th scope="col" className={th}>Costo anual en us$</th>
                      <th scope="col" className={th}>Tasa anual</th>
                      <th scope="col" className={th}>Plazo</th>
                      <th scope="col" className={th}>Disponible</th>
                      <th scope="col" className={th}>Sugerido</th>
                      <th scope="col" className={th}>Costo en us$</th>
                      {puedeEditar && <th scope="col" className={th}><span className="sr-only">Acción</span></th>}
                    </tr>
                  </thead>
                  <tbody>
                    {f.opciones.map((o) => (
                      <tr key={o.idLinea} className="border-b border-border last:border-0">
                        <th scope="row" className="px-3 py-1 text-left font-normal">{o.tipoTexto} · {o.entidad}</th>
                        <td className={`${td} font-medium`}>{formatNumero(o.costoAnualUsd, { max: 1 })} %{o.revisar && <span className="block text-xs font-normal text-status-warning">Sale menor que cero: revisá el recargo sobre el precio de contado y las comisiones</span>}</td>
                        <td className={td}>{formatNumero(o.tasaAnual, { max: 1 })} % en {o.moneda === "USD" ? "us$" : "$"}</td>
                        <td className={td}>{o.plazoDias} días{o.venceAntes && <span className="block text-xs text-status-warning">Vence antes de que la caja se recupere</span>}</td>
                        <td className={td}>{formatMoneda(o.disponible, fmtMon(o.moneda))}</td>
                        <td className={td}>{o.montoUsd > 0 ? formatMoneda(o.montoUsd, "Dolares") : <span className="text-ink-secondary">No hace falta</span>}</td>
                        <td className={td}>{o.montoUsd > 0 ? formatMoneda(o.costoUsd, "Dolares") : "—"}</td>
                        {puedeEditar && (
                          <td className="px-3 py-1 text-right">
                            <Button size="sm" variant="secondary" disabled={esBase || o.disponibleUsd <= 0}
                              title={esBase ? "El Base queda como está: creá un escenario para aplicarla" : undefined}
                              onClick={() => setAplicando({ op: o, montoUsd: o.montoUsd || Math.round(o.disponibleUsd), fecha: f.fecha! })}>Aplicar</Button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {esBase && f.opciones.length > 0 && puedeEditar && <p className="mt-1 text-xs text-ink-secondary">Son sugerencias: para aplicar una, creá un escenario desde el Base y aplicala ahí.</p>}
            {f.opciones.length > 0 && <NotaLinea className="mt-1">{"Al devolver cada crédito la caja vuelve a bajar: después de aplicar, recalculá para ver si aparece otro quiebre."}</NotaLinea>}
          </>
        )}
        {quitar.isError && <p className="mt-2 text-sm text-status-danger">{mensaje(quitar.error, "No se pudo quitar.")}</p>}
      </section>

      {f && f.aplicadas.length > 0 && (
        <section>
          <h2 className="mb-2 text-sm font-semibold">Aplicadas en este escenario</h2>
          <div className="overflow-auto rounded border border-border">
            <table className="min-w-full text-sm">
              <thead className="bg-surface-sunken">
                <tr>
                  <th scope="col" className={thL}>Forma</th>
                  <th scope="col" className={th}>Fecha</th>
                  <th scope="col" className={th}>Monto</th>
                  <th scope="col" className={th}>Devolución</th>
                  {puedeEditar && <th scope="col" className={th}><span className="sr-only">Acción</span></th>}
                </tr>
              </thead>
              <tbody>
                {f.aplicadas.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0">
                    <th scope="row" className="px-3 py-1 text-left font-normal">
                      {p.tipoTexto} · {p.entidad}
                      {!p.propia && <span className="ml-2 text-xs text-ink-secondary">(viene del escenario del que sale)</span>}
                    </th>
                    <td className={td}>{formatFecha(p.fecha)}</td>
                    <td className={td}>{formatMoneda(p.montoMoneda, fmtMon(p.moneda))}</td>
                    <td className={td}>{formatFecha(p.vencimiento)}, a {formatNumero(p.tasaAnual, { max: 1 })} % anual</td>
                    {puedeEditar && (
                      <td className="px-3 py-1 text-right">
                        {p.propia && <Button size="sm" variant="danger" disabled={quitar.isPending} onClick={() => quitar.mutate(p.id)}>Quitar</Button>}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Líneas de crédito</h2>
          {puedeEditar && <Button size="sm" variant="secondary" onClick={() => setLinea({ id: null, datos: { ...VACIA } })}>Nueva línea</Button>}
        </div>
        {lin.isLoading && <LoadingState rows={3} />}
        {lin.isError && <ErrorState message="No se pudieron cargar las líneas." onRetry={() => lin.refetch()} />}
        {sinLineas && <p className="text-sm text-ink-secondary">Todavía no hay líneas cargadas. Son las mismas para todos los escenarios.</p>}
        {lin.data && lin.data.lineas.length > 0 && (
          <div className="overflow-auto rounded border border-border">
            <table className="min-w-full text-sm">
              <thead className="bg-surface-sunken">
                <tr>
                  <th scope="col" className={thL}>Línea</th>
                  <th scope="col" className={th}>Tope</th>
                  <th scope="col" className={th}>Ya usado</th>
                  <th scope="col" className={th}>Tasa anual</th>
                  <th scope="col" className={th}>Plazo</th>
                  <th scope="col" className={th}>Vigente hasta</th>
                  {puedeEditar && <th scope="col" className={th}><span className="sr-only">Acción</span></th>}
                </tr>
              </thead>
              <tbody>
                {lin.data.lineas.map((l: LineaCredito) => (
                  <tr key={l.id} className="border-b border-border last:border-0">
                    <th scope="row" className="px-3 py-1 text-left font-normal">{tipos?.[l.tipo] ?? l.tipo} · {l.entidad}</th>
                    <td className={td}>{formatMoneda(l.tope, fmtMon(l.moneda))}</td>
                    <td className={td}>{formatMoneda(l.usado, fmtMon(l.moneda))}</td>
                    <td className={td}>{formatNumero(l.tasaAnual, { max: 1 })} %</td>
                    <td className={td}>{l.plazoDias} días</td>
                    <td className={td}>{l.vigenciaHasta ? formatFecha(l.vigenciaHasta) : "—"}</td>
                    {puedeEditar && (
                      <td className="space-x-2 px-3 py-1 text-right">
                        <Button size="sm" variant="ghost" onClick={() => setLinea({ id: l.id, datos: { ...l, vigenciaHasta: l.vigenciaHasta?.slice(0, 10) ?? null } })}>Editar</Button>
                        <Button size="sm" variant="danger" onClick={() => setLinea({ id: l.id, datos: l, baja: true })}>Dar de baja</Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <SideDrawer open={aplicando !== null} onClose={() => { setAplicando(null); aplicar.reset(); }} maxWidthClass="max-w-md"
        title={aplicando ? `Aplicar ${aplicando.op.tipoTexto} · ${aplicando.op.entidad}` : ""}>
        {aplicando && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); aplicar.mutate(aplicando); }}>
            <p className="text-sm text-ink-secondary">
              Queda en este escenario: el crédito entra en la fecha elegida y se devuelve con intereses {aplicando.op.cuotas > 1 ? `en ${aplicando.op.cuotas} cuotas mensuales` : `a los ${aplicando.op.plazoDias} días`}.
              Disponible: {formatMoneda(aplicando.op.disponibleUsd, "Dolares")}.
            </p>
            <label className="block text-sm">
              <span className="mb-1 block text-xs font-medium text-ink-secondary">Monto (us$)</span>
              <MoneyInput moneda="Dolares" value={aplicando.montoUsd} onChange={(v) => setAplicando({ ...aplicando, montoUsd: v })} className={inputCls} />
            </label>
            <label className="block text-sm">
              <span className="mb-1 block text-xs font-medium text-ink-secondary">Fecha</span>
              <input type="date" className={inputCls} value={aplicando.fecha.slice(0, 10)} required onChange={(e) => setAplicando({ ...aplicando, fecha: e.target.value })} />
            </label>
            {aplicar.isError && <p className="text-sm text-status-danger">{mensaje(aplicar.error, "No se pudo aplicar.")}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setAplicando(null)}>Cancelar</Button>
              <Button type="submit" variant="primary" disabled={aplicar.isPending || aplicando.montoUsd <= 0}>{aplicar.isPending ? "Aplicando…" : "Aplicar"}</Button>
            </div>
          </form>
        )}
      </SideDrawer>

      <SideDrawer open={linea !== null} onClose={() => { setLinea(null); guardarLinea.reset(); }} maxWidthClass="max-w-md"
        title={linea?.baja ? "Dar de baja la línea" : linea?.id ? "Editar línea de crédito" : "Nueva línea de crédito"}>
        {linea && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); guardarLinea.mutate(linea); }}>
            {linea.baja ? (
              <p className="text-sm">Se da de baja {tipos?.[linea.datos.tipo]} · <span className="font-medium">{linea.datos.entidad}</span>. Deja de sugerirse en todos los escenarios.</p>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Forma</span>
                    <select className={inputCls} value={linea.datos.tipo} onChange={(e) => setLinea({ ...linea, datos: { ...linea.datos, tipo: e.target.value as TipoLinea } })}>
                      {tipos && Object.entries(tipos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </select>
                  </label>
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Moneda</span>
                    <select className={inputCls} value={linea.datos.moneda} onChange={(e) => setLinea({ ...linea, datos: { ...linea.datos, moneda: e.target.value as "ARS" | "USD" } })}>
                      <option value="ARS">Pesos</option><option value="USD">Dólares</option>
                    </select>
                  </label>
                </div>
                <label className="block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-secondary">Banco o proveedor</span>
                  <input className={inputCls} value={linea.datos.entidad} maxLength={100} required onChange={(e) => setLinea({ ...linea, datos: { ...linea.datos, entidad: e.target.value } })} />
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Tope</span>
                    <MoneyInput moneda={fmtMon(linea.datos.moneda)} value={linea.datos.tope} className={inputCls} onChange={(v) => setLinea({ ...linea, datos: { ...linea.datos, tope: v } })} />
                  </label>
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Ya usado (deuda vigente)</span>
                    <MoneyInput moneda={fmtMon(linea.datos.moneda)} value={linea.datos.usado} className={inputCls} onChange={(v) => setLinea({ ...linea, datos: { ...linea.datos, usado: v } })} />
                  </label>
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Tasa anual (%)</span>
                    <NumberInput value={linea.datos.tasaAnual} maxDecimales={2} className={inputCls} onChange={(v) => setLinea({ ...linea, datos: { ...linea.datos, tasaAnual: v ?? 0 } })} />
                  </label>
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Plazo (días)</span>
                    <NumberInput value={linea.datos.plazoDias} maxDecimales={0} className={inputCls} onChange={(v) => setLinea({ ...linea, datos: { ...linea.datos, plazoDias: v ?? 0 } })} />
                  </label>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Recargo sobre contado (%)</span>
                    <NumberInput value={linea.datos.recargoPct} maxDecimales={2} className={inputCls} onChange={(v) => setLinea({ ...linea, datos: { ...linea.datos, recargoPct: v ?? 0 } })} />
                  </label>
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Comisión al otorgarlo (%)</span>
                    <NumberInput value={linea.datos.comisionPct} maxDecimales={2} className={inputCls} onChange={(v) => setLinea({ ...linea, datos: { ...linea.datos, comisionPct: v ?? 0 } })} />
                  </label>
                </div>
                <label className="block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-secondary">Devolución</span>
                  <select className={inputCls} value={linea.datos.amortizacion} onChange={(e) => setLinea({ ...linea, datos: { ...linea.datos, amortizacion: e.target.value as Amortizacion } })}>
                    <option value="vencimiento">Todo al vencimiento</option>
                    <option value="frances">Cuotas mensuales iguales (francés)</option>
                    <option value="aleman">Capital igual cada mes (alemán)</option>
                  </select>
                </label>
                <label className="block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-secondary">Vigente hasta (opcional)</span>
                  <input type="date" className={inputCls} value={linea.datos.vigenciaHasta ?? ""} onChange={(e) => setLinea({ ...linea, datos: { ...linea.datos, vigenciaHasta: e.target.value || null } })} />
                </label>
                <NotaLinea>{"El costo en dólares de cada opción junta la tasa, el recargo sobre el precio de contado, la comisión y las cuotas, con el dólar del escenario."}</NotaLinea>
              </>
            )}
            {guardarLinea.isError && <p className="text-sm text-status-danger">{mensaje(guardarLinea.error, "No se pudo guardar.")}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setLinea(null)}>Cancelar</Button>
              <Button type="submit" variant={linea.baja ? "danger" : "primary"} disabled={guardarLinea.isPending || (!linea.baja && (!linea.datos.entidad.trim() || linea.datos.tope <= 0 || linea.datos.plazoDias <= 0))}>
                {guardarLinea.isPending ? "Guardando…" : linea.baja ? "Dar de baja" : "Guardar"}
              </Button>
            </div>
          </form>
        )}
      </SideDrawer>
    </div>
  );
}
