"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { NumberInput } from "@/components/ui/NumberInput";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda, formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import { cambiarLotePlan, guardarParametros, marcarLluvioso, planCampanias, type CeldaPlan, type PlanCampanias as Plan } from "@/services/simuladorApi";

const th = "whitespace-nowrap border-b border-border px-3 py-2 text-right font-medium";
const thL = "whitespace-nowrap border-b border-border px-3 py-2 text-left font-medium";
const td = "whitespace-nowrap px-3 py-1 text-right tabular-nums";
const tdL = "whitespace-nowrap px-3 py-1 text-left";
const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const mensaje = (e: unknown, def: string) => (e instanceof ApiError && e.status === 422 ? e.message : def);
const corta = (c: string) => `${c.slice(2, 4)}/${c.slice(7, 9)}`;
const usd = (x: number | null | undefined) => (x === null || x === undefined ? "—" : formatMoneda(x, "Dolares"));
const num = (x: number | null | undefined, max = 0) => (x === null || x === undefined ? "—" : formatNumero(x, { max }));

function textoCelda(c: CeldaPlan) {
  return c.cultivos.length ? c.cultivos.map((x) => x.nombre).join(" + ") : "Sin sembrar";
}

/** Plan de varias campañas: qué va en cada lote (rotación o cambiado), los objetivos y lo que da cada campaña. */
export function PlanCampanias({ idEsc, esBase, puedeEditar, onCambio }: { idEsc: number; esBase: boolean; puedeEditar: boolean; onCambio: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["simulador-plan", idEsc], queryFn: () => planCampanias(idEsc) });
  const listo = () => { qc.invalidateQueries({ queryKey: ["simulador-plan"] }); onCambio(); };
  const [celda, setCelda] = useState<{ lote: number; numero: string; campania: string; c1: number | null; c2: number | null } | null>(null);
  const cambiar = useMutation({
    mutationFn: (x: { lote: number; campania: string; cultivos: number[] | null }) => cambiarLotePlan(idEsc, x.lote, x.campania, x.cultivos),
    onSuccess: () => { setCelda(null); listo(); },
  });
  const lluvioso = useMutation({ mutationFn: (x: { campania: string; lluvioso: boolean }) => marcarLluvioso(idEsc, x.campania, x.lluvioso), onSuccess: listo });
  const objetivo = useMutation({
    mutationFn: (x: { clave: string; campania: string; valor: number }) => guardarParametros(idEsc, [{ clave: x.clave, ambito: "", campania: x.campania, valor: x.valor }]),
    onSuccess: listo,
  });

  if (q.isLoading) return <LoadingState rows={6} />;
  if (q.isError || !q.data) return <ErrorState message="No se pudo cargar el plan de campañas." onRetry={() => q.refetch()} />;
  const p: Plan = q.data;
  const editable = puedeEditar && !esBase;
  const cultivosRes = Array.from(new Set(p.resumen.flatMap((r) => Object.keys(r.porCultivo)))).sort();
  const res = (c: string) => p.resumen.find((r) => r.campania === c)!;

  return (
    <div className="space-y-6">
      {esBase && <p className="text-sm text-ink-secondary">En el Base se ve la rotación de cada lote. Para cambiar cultivos u objetivos, creá un escenario desde el Base.</p>}
      {p.avisos.length > 0 && (
        <ul className="space-y-1 rounded border border-status-warning/40 bg-status-warning/5 px-3 py-2 text-sm">
          {p.avisos.map((a, i) => <li key={i}><span className="font-medium">{corta(a.campania)}</span> · {a.texto}</li>)}
        </ul>
      )}

      <section>
        <h2 className="mb-1 text-sm font-semibold">Lotes por campaña</h2>
        <p className="mb-2 text-xs text-ink-secondary">
          La campaña en curso es el plan agrícola cargado. Después sigue la transición a campo ganadero: los lotes agrícolas pasan a pastura en los otoños de 2027 a 2029 y quedan verdeos y maíz para silo; lo que no tiene calendario rota.
          El girasol no vuelve al mismo lote antes de 4 años ni pasa el 25 % de la superficie agrícola. Los lotes de verdeos y pasturas repiten su forraje.
          {editable && " Tocá una celda para cambiarla: las campañas siguientes rotan desde ese cambio."}
        </p>
        <div className="overflow-auto rounded border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-sunken"><tr>
              <th scope="col" className={thL}>Lote</th><th scope="col" className={th}>ha</th>
              {p.campanias.map((c) => <th key={c} scope="col" className={thL}>{c}</th>)}
            </tr></thead>
            <tbody>
              {p.lotes.map((l) => (
                <tr key={l.lote} className="border-b border-border last:border-0">
                  <td className={`${tdL} font-medium`}>{l.numero}</td>
                  <td className={td}>
                    {num(l.ha, 1)}
                    {l.haEncharcada > 0 && <div className="text-xs text-ink-secondary" title="Superficie que se encharca en años lluviosos (imágenes satelitales 2017-2026)">{num(l.haEncharcada, 1)} se encharcan</div>}
                  </td>
                  {p.campanias.map((c) => {
                    const x = l.celdas[c];
                    const estilo = x.origen === "usuario" ? "font-semibold text-ink-primary" : x.origen === "rotacion" ? "text-ink-secondary" : "";
                    const contenido = <>{textoCelda(x)}{x.uso === "ganadero" && <span className="ml-1 text-xs text-ink-secondary">(hacienda)</span>}</>;
                    return (
                      <td key={c} className={`${tdL} ${estilo}`}>
                        {editable
                          ? <button type="button" className="text-left underline-offset-2 hover:underline" title={x.origen === "usuario" ? "Cambiado en el escenario" : x.origen === "rotacion" ? "Rotación del lote" : "Plan agrícola cargado"}
                              onClick={() => setCelda({ lote: l.lote, numero: l.numero, campania: c, c1: x.cultivos[0]?.id ?? null, c2: x.cultivos[1]?.id ?? null })}>{contenido}</button>
                          : contenido}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-1 text-xs text-ink-secondary">En gris, lo que sale de la rotación; en negrita, lo cambiado en el escenario.</p>
      </section>

      <section>
        <h2 className="mb-2 text-sm font-semibold">Superficie y objetivos por campaña</h2>
        <div className="overflow-auto rounded border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-sunken"><tr>
              <th scope="col" className={thL}><span className="sr-only">Concepto</span></th>
              {p.campanias.map((c) => <th key={c} scope="col" className={th}>{c}</th>)}
            </tr></thead>
            <tbody>
              <tr className="border-b border-border">
                <td className={tdL} title="En los años lluviosos cada lote pierde la superficie que se encharca">Año lluvioso</td>
                {p.campanias.map((c) => (
                  <td key={c} className={td}>
                    {editable
                      ? <input type="checkbox" aria-label={`Campaña ${c} lluviosa`} checked={res(c).lluvioso} disabled={lluvioso.isPending}
                          onChange={(e) => lluvioso.mutate({ campania: c, lluvioso: e.target.checked })} />
                      : (res(c).lluvioso ? "Sí" : "")}
                  </td>
                ))}
              </tr>
              {cultivosRes.map((n) => (
                <tr key={n} className="border-b border-border">
                  <td className={tdL}>{n} (ha)</td>
                  {p.campanias.map((c) => <td key={c} className={td}>{num(res(c).porCultivo[n], 1)}</td>)}
                </tr>
              ))}
              <tr className="border-b border-border font-medium"><td className={tdL}>Superficie agrícola (ha)</td>{p.campanias.map((c) => <td key={c} className={td}>{num(res(c).haAgricola, 1)}</td>)}</tr>
              <tr className="border-b border-border font-medium"><td className={tdL}>Superficie ganadera (ha)</td>{p.campanias.map((c) => <td key={c} className={td}>{num(res(c).haGanadera, 1)}</td>)}</tr>
              <FilaObjetivo titulo="Meta de vientres" clave="gan.meta_vientres" p={p} editable={editable} guardar={(campania, valor) => objetivo.mutate({ clave: "gan.meta_vientres", campania, valor })} />
              <FilaObjetivo titulo="Compra de vaquillonas preñadas (cab)" clave="gan.compra_vaquillonas" p={p} editable={editable} guardar={(campania, valor) => objetivo.mutate({ clave: "gan.compra_vaquillonas", campania, valor })} />
              <tr className="border-b border-border">
                <td className={tdL}>Edad al primer servicio</td>
                {p.campanias.map((c) => (
                  <td key={c} className={td}>
                    {editable
                      ? <select aria-label={`Edad al primer servicio ${c}`} className={inputCls} value={res(c).objetivos["gan.edad_servicio"] ?? 27}
                          onChange={(e) => objetivo.mutate({ clave: "gan.edad_servicio", campania: c, valor: Number(e.target.value) })}>
                          <option value={15}>15 meses</option><option value={27}>27 meses</option>
                        </select>
                      : `${num(res(c).objetivos["gan.edad_servicio"])} meses`}
                  </td>
                ))}
              </tr>
              <tr className="border-b border-border last:border-0">
                <td className={tdL}>Machos</td>
                {p.campanias.map((c) => (
                  <td key={c} className={td}>
                    {editable
                      ? <select aria-label={`Machos ${c}`} className={inputCls} value={res(c).objetivos["gan.ciclo"] ?? 0}
                          onChange={(e) => objetivo.mutate({ clave: "gan.ciclo", campania: c, valor: Number(e.target.value) })}>
                          <option value={0}>Venta al destete</option><option value={1}>Recría</option>
                        </select>
                      : (res(c).objetivos["gan.ciclo"] ? "Recría" : "Venta al destete")}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
        {objetivo.isError && <p className="mt-1 text-sm text-status-danger">{mensaje(objetivo.error, "No se pudo guardar el objetivo.")}</p>}
      </section>

      <section>
        <h2 className="mb-1 text-sm font-semibold">Cómo da cada campaña</h2>
        {!p.simulacion ? <p className="text-sm text-ink-secondary">Todavía no hay una simulación de este escenario.</p> : (
          <>
            <p className="mb-2 text-xs text-ink-secondary">Simulación del {formatFecha(p.simulacion.ejecutada.slice(0, 10))}. Importes en us$.</p>
            <div className="overflow-auto rounded border border-border">
              <table className="min-w-full text-sm">
                <thead className="bg-surface-sunken"><tr>
                  <th scope="col" className={thL}><span className="sr-only">Indicador</span></th>
                  {p.campanias.map((c) => <th key={c} scope="col" className={th}>{c}</th>)}
                </tr></thead>
                <tbody>
                  <Fila titulo="Margen agrícola" p={p} valor={(r) => usd(r.margenAgricolaUsd)} />
                  <Fila titulo="por ha agrícola" p={p} valor={(r) => usd(r.margenAgricolaHa)} sub />
                  <Fila titulo="Margen ganadero" p={p} valor={(r) => usd(r.margenGanaderoUsd)} />
                  <Fila titulo="por ha ganadera" p={p} valor={(r) => usd(r.margenGanaderoHa)} sub />
                  <Fila titulo="Resultado antes de impuestos" p={p} valor={(r) => usd(r.resultadoUsd)} fuerte />
                  <Fila titulo="Implantación de pasturas (inversión)" p={p} valor={(r) => (r.implantacionUsd ? usd(r.implantacionUsd) : "—")} />
                  <Fila titulo="Más: hacienda producida" p={p} valor={(r) => usd(r.variacionProduccionUsd)} />
                  <Fila titulo="Más: cambio de precio de la hacienda" p={p} valor={(r) => usd(r.variacionPrecioUsd)} />
                  <Fila titulo="Resultado económico" p={p} valor={(r) => usd(r.resultadoEconomicoUsd)} fuerte />
                  <Fila titulo="Capital: tierra y hacienda" p={p} valor={(r) => usd(r.capitalUsd)} />
                  <Fila titulo="Rentabilidad sobre el capital" p={p} valor={(r) => (r.rentabilidadPct === null || r.rentabilidadPct === undefined ? "—"
                    : <span className={r.rentabilidadPct < (r.tasaReferenciaPct ?? 0) ? "text-status-warning" : ""}>{num(r.rentabilidadPct, 2)} % (plazo fijo {num(r.tasaReferenciaPct, 1)} %)</span>)} fuerte />
                  <Fila titulo="Caja que genera la campaña (antes de retiros)" p={p} valor={(r) => usd(r.flujoCajaUsd)} />
                  <Fila titulo="Caja mínima" p={p} valor={(r) => (r.saldoMinimoUsd === null || r.saldoMinimoUsd === undefined ? "—"
                    : <span className={r.saldoMinimoUsd < 0 ? "text-status-danger" : ""}>{usd(r.saldoMinimoUsd)}</span>)} fuerte />
                  <Fila titulo="en la semana del" p={p} valor={(r) => (r.fechaSaldoMinimo ? formatFecha(r.fechaSaldoMinimo) : "—")} sub />
                  <Fila titulo="Financiamiento que haría falta" p={p} valor={(r) => (r.necesidadFinanciamientoUsd ? usd(r.necesidadFinanciamientoUsd) : "—")} />
                  <Fila titulo="Vientres al cierre" p={p} valor={(r) => num(r.vientresCierre)} />
                  <Fila titulo="Cabezas al cierre" p={p} valor={(r) => num(r.cabezasCierre)} />
                  <Fila titulo="Hacienda en invierno (EV)" p={p} valor={(r) => (r.evInvierno === null || r.evInvierno === undefined ? "—"
                    : <span className={r.capacidadEv && r.evInvierno > r.capacidadEv ? "text-status-warning" : ""}>{num(r.evInvierno, 0)} de {num(r.capacidadEv, 0)}</span>)} />
                  <Fila titulo="con verdeos, diferido, silo y pasturas en" p={p} valor={(r) => `${num(r.haForraje, 1)} ha`} sub />
                  <Fila titulo="Valor de la hacienda" p={p} valor={(r) => usd(r.valorHaciendaUsd)} />
                </tbody>
              </table>
            </div>
            <p className="mt-1 text-xs text-ink-secondary">
              La compra de vientres es inversión: sale de la caja pero no del resultado, y suma al valor de la hacienda.
              Retener terneras baja la venta del año y también suma al valor de la hacienda.
            </p>
          </>
        )}
      </section>

      <SideDrawer open={celda !== null} onClose={() => { setCelda(null); cambiar.reset(); }} maxWidthClass="max-w-md"
        title={celda ? `Lote ${celda.numero} · ${celda.campania}` : ""}>
        {celda && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); cambiar.mutate({ lote: celda.lote, campania: celda.campania, cultivos: [celda.c1, celda.c2].filter((x): x is number => x !== null) }); }}>
            {(["c1", "c2"] as const).map((k, i) => (
              <label key={k} className="block text-sm">
                <span className="mb-1 block text-xs font-medium text-ink-secondary">{i === 0 ? "Cultivo" : "Segundo cultivo (opcional)"}</span>
                <select className={inputCls} value={celda[k] ?? ""} onChange={(e) => setCelda({ ...celda, [k]: e.target.value ? Number(e.target.value) : null })}>
                  <option value="">{i === 0 ? "Sin sembrar" : "Ninguno"}</option>
                  {p.opciones.map((o) => <option key={o.id} value={o.id}>{o.nombre}{o.forraje ? " (hacienda)" : ""}</option>)}
                </select>
              </label>
            ))}
            {cambiar.isError && <p className="text-sm text-status-danger">{mensaje(cambiar.error, "No se pudo guardar.")}</p>}
            <div className="flex justify-between gap-2">
              <Button type="button" variant="ghost" disabled={cambiar.isPending} onClick={() => cambiar.mutate({ lote: celda.lote, campania: celda.campania, cultivos: null })}>Volver a la rotación</Button>
              <Button type="submit" variant="primary" disabled={cambiar.isPending}>Guardar</Button>
            </div>
          </form>
        )}
      </SideDrawer>
    </div>
  );
}

function Fila({ titulo, p, valor, sub, fuerte }: { titulo: string; p: Plan; valor: (r: Plan["resumen"][number]) => React.ReactNode; sub?: boolean; fuerte?: boolean }) {
  return (
    <tr className={`border-b border-border last:border-0 ${fuerte ? "font-medium" : ""}`}>
      <td className={`${tdL} ${sub ? "pl-6 text-xs text-ink-secondary" : ""}`}>{titulo}</td>
      {p.resumen.map((r) => <td key={r.campania} className={`${td} ${sub ? "text-xs text-ink-secondary" : ""}`}>{valor(r)}</td>)}
    </tr>
  );
}

function FilaObjetivo({ titulo, clave, p, editable, guardar }: { titulo: string; clave: string; p: Plan; editable: boolean; guardar: (campania: string, valor: number) => void }) {
  return (
    <tr className="border-b border-border">
      <td className={tdL}>{titulo}</td>
      {p.resumen.map((r) => (
        <td key={r.campania} className={td}>
          {editable
            ? <NumberInput value={r.objetivos[clave] ?? 0} maxDecimales={0} className={`${inputCls} text-right`}
                title={`${titulo} ${r.campania}`}
                onChange={(v) => { if (v !== null && v !== undefined && v !== (r.objetivos[clave] ?? 0)) guardar(r.campania, v); }} />
            : num(r.objetivos[clave])}
        </td>
      ))}
    </tr>
  );
}
