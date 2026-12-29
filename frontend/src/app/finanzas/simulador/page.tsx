"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { Financiamiento } from "@/components/simulador/Financiamiento";
import { Riesgo } from "@/components/simulador/Riesgo";
import { Oportunidades } from "@/components/simulador/Oportunidades";
import { Sensibilidad } from "@/components/simulador/Sensibilidad";
import { Inversiones } from "@/components/simulador/Inversiones";
import { PlanCampanias } from "@/components/simulador/PlanCampanias";
import { PlanReal } from "@/components/simulador/PlanReal";
import { Backtest } from "@/components/simulador/Backtest";
import { Escenarios } from "@/components/simulador/Escenarios";
import { DetalleCelda } from "@/components/simulador/DetalleCelda";
import { GraficoSaldo } from "@/components/simulador/GraficoSaldo";
import { PlanillaFlujo, type CeldaElegida } from "@/components/simulador/PlanillaFlujo";
import { PlanillaParametros } from "@/components/simulador/PlanillaParametros";
import { IngresosEgresos } from "@/components/simulador/IngresosEgresos";
import { Produccion } from "@/components/simulador/Produccion";
import { Supuestos } from "@/components/simulador/Supuestos";
import { celdas, columnas, tituloPeriodo, type Moneda, type VerPor } from "@/components/simulador/datos";
import { Button, buttonClass } from "@/components/ui/Button";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { Tabs } from "@/components/ui/Tabs";
import { TiraIndicadores } from "@/components/ui/TiraIndicadores";
import { formatFecha, formatFechaHora, formatMoneda, type MonedaFormato } from "@/lib/format";
import { API_BASE_URL, ApiError } from "@/services/apiClient";
import {
  bajaEscenario, crearEscenario, escenarioBase, guardarParametros, listarEscenarios, modificarEscenario, obtenerSimulacion,
  parametrosEscenario, recalcular, supuestosSimulacion,
  type CambioParametro, type Simulacion,
} from "@/services/simuladorApi";

type Pestana = "resumen" | "parametros" | "produccion" | "ingresos" | "supuestos" | "escenarios" | "financiamiento" | "riesgo" | "inversiones" | "sensibilidad" | "planreal" | "pasado" | "oportunidades" | "plan";
type Tema = "agricultura" | "hacienda" | "precios" | "gastos" | "impuestos" | "extremos" | "oportunidades";
const TEMAS: { id: Tema; label: string }[] = [
  { id: "agricultura", label: "Agricultura" }, { id: "hacienda", label: "Hacienda" },
  { id: "precios", label: "Precios y tipo de cambio" }, { id: "gastos", label: "Gastos" },
  { id: "impuestos", label: "Impuestos" }, { id: "extremos", label: "Pesimista y optimista" },
  { id: "oportunidades", label: "Oportunidades" },
];

export default function SimuladorPage() {
  return <Suspense fallback={<main className="px-6 py-3"><LoadingState rows={6} /></main>}><Simulador /></Suspense>;
}

function Simulador() {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const qc = useQueryClient();
  const { usuario } = useAuth();
  const puedeEditar = usuario?.rol === "Administrador";

  const pestana = (sp.get("tab") as Pestana) || "resumen";
  const verPor = (sp.get("ver") as VerPor) || "mes";
  const moneda = (sp.get("moneda") as Moneda) || "ARS";
  const tema = (sp.get("tema") as Tema) || "agricultura";
  const setParam = (cambios: Record<string, string>) => {
    const p = new URLSearchParams(sp.toString());
    Object.entries(cambios).forEach(([k, v]) => p.set(k, v));
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };

  const [anterior, setAnterior] = useState<Simulacion | null>(null);
  const base = useQuery({ queryKey: ["simulador-base"], queryFn: escenarioBase, staleTime: 5 * 60_000 });
  const escs = useQuery({ queryKey: ["simulador-escenarios"], queryFn: listarEscenarios, enabled: !!base.data });
  const idEsc = Number(sp.get("esc")) || base.data?.id;
  const escActual = escs.data?.find((e) => e.id === idEsc);
  const esBase = idEsc === base.data?.id;
  // Simulación recién recalculada por escenario; si no, la última guardada.
  const [recien, setRecien] = useState<Record<number, number>>({});
  const idSim: number | null = (idEsc && recien[idEsc]) || (esBase ? base.data?.ultima?.id : escActual?.idSimulacion) || null;

  const [formEsc, setFormEsc] = useState<{ modo: "nuevo" | "renombrar" | "baja"; nombre: string; descripcion: string } | null>(null);
  const invalidarEscs = () => qc.invalidateQueries({ queryKey: ["simulador-escenarios"] });
  const elegirEsc = (id: number) => { setAnterior(null); setParam({ esc: String(id) }); };
  const accionEsc = useMutation({
    mutationFn: async (f: NonNullable<typeof formEsc>) => {
      if (f.modo === "nuevo") return (await crearEscenario({ nombre: f.nombre.trim(), idPadre: idEsc!, descripcion: f.descripcion.trim() || null })).id;
      if (f.modo === "renombrar") { await modificarEscenario(idEsc!, { nombre: f.nombre.trim(), descripcion: f.descripcion.trim() || null }); return idEsc!; }
      await bajaEscenario(idEsc!); return base.data!.id;
    },
    onSuccess: (id) => { setFormEsc(null); invalidarEscs(); qc.invalidateQueries({ queryKey: ["simulador-comparar"] }); elegirEsc(id); },
  });

  const sim = useQuery({ queryKey: ["simulador-sim", idSim], queryFn: () => obtenerSimulacion(idSim!), enabled: idSim !== null, staleTime: Infinity });
  const supuestos = useQuery({ queryKey: ["simulador-supuestos", idSim], queryFn: () => supuestosSimulacion(idSim!), enabled: idSim !== null, staleTime: Infinity });
  const params = useQuery({
    queryKey: ["simulador-parametros", idEsc, tema], queryFn: () => parametrosEscenario(idEsc!, tema),
    enabled: idEsc !== undefined && pestana === "parametros",
  });

  // Cambios guardados que todavía no entraron en una simulación (sobreviven a recargar la página).
  const clavePend = `simulador-pendientes-${idEsc}`;
  const [pendientes, setPendientes] = useState(0);
  useEffect(() => { if (idEsc) setPendientes(Number(sessionStorage.getItem(clavePend) || 0)); }, [idEsc, clavePend]);
  const marcarPendientes = (n: number) => { setPendientes(n); if (n) sessionStorage.setItem(clavePend, String(n)); else sessionStorage.removeItem(clavePend); };

  const recalc = useMutation({
    mutationFn: () => recalcular(idEsc!),
    onSuccess: (r) => {
      setAnterior(sim.data ?? null);
      setRecien((x) => ({ ...x, [idEsc!]: r.idSimulacion }));
      invalidarEscs();
      marcarPendientes(0);
      qc.invalidateQueries({ queryKey: ["simulador-parametros"] });
    },
  });
  const guardar = useMutation({
    mutationFn: (cambios: CambioParametro[]) => guardarParametros(idEsc!, cambios),
    onSuccess: (r) => { marcarPendientes(pendientes + r.guardados); qc.invalidateQueries({ queryKey: ["simulador-parametros"] }); },
  });

  const [abiertas, setAbiertas] = useState<Set<string>>(new Set());
  const [elegida, setElegida] = useState<{ col: string; actividad: string; rubro: string } | null>(null);
  const eleccion: CeldaElegida | null = useMemo(() => {
    if (!elegida || !sim.data) return null;
    const cols = columnas(sim.data, verPor, abiertas);
    const columna = cols.find((c) => c.clave === elegida.col);
    const celda = columna && celdas(sim.data, cols, moneda).get(`${elegida.col}|${elegida.actividad}|${elegida.rubro}`);
    return columna && celda ? { columna, actividad: elegida.actividad, rubro: elegida.rubro, celda } : null;
  }, [elegida, sim.data, verPor, abiertas, moneda]);

  const s = sim.data;
  const fmt: MonedaFormato = moneda === "USD" ? "Dolares" : "Pesos";
  const usd = moneda === "USD";
  const tcHoy = s && s.saldoInicialUsd ? s.saldoInicialArs / s.saldoInicialUsd : 0;
  const dif = (nuevo: number, viejo: number | undefined) => {
    if (viejo === undefined || Math.abs(nuevo - viejo) < 0.5) return null;
    return `${nuevo > viejo ? "+ " : "- "}${formatMoneda(Math.abs(nuevo - viejo), fmt)} contra la anterior`;
  };
  const cargando = base.isLoading || (idSim !== null && sim.isLoading);
  const error = base.isError || sim.isError;
  const cantSupuestos = supuestos.data?.length ?? 0;

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Simulador" ayuda="Saldo de caja proyectado desde el saldo real de hoy, con lo que ya está comprometido y lo que se supone que va a pasar." />

      <div className="mb-2 flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm">
          <span className="text-ink-secondary">Escenario</span>
          <select className="rounded-md border border-border bg-surface px-2 py-1 text-sm font-medium" value={idEsc ?? ""}
            onChange={(e) => elegirEsc(Number(e.target.value))} disabled={!escs.data}>
            {(escs.data ?? (base.data ? [{ id: base.data.id, nombre: base.data.nombre }] : [])).map((e) => <option key={e.id} value={e.id}>{e.nombre}</option>)}
          </select>
        </label>
        {puedeEditar && escs.data && (
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={() => setFormEsc({ modo: "nuevo", nombre: "", descripcion: "" })}>Nuevo escenario</Button>
            {!esBase && escActual && <Button variant="secondary" onClick={() => setFormEsc({ modo: "renombrar", nombre: escActual.nombre, descripcion: escActual.descripcion ?? "" })}>Renombrar</Button>}
            {!esBase && escActual && <Button variant="secondary" onClick={() => setFormEsc({ modo: "baja", nombre: escActual.nombre, descripcion: "" })}>Dar de baja</Button>}
          </div>
        )}
        {s && <span className="text-sm text-ink-secondary">Simulación del {formatFechaHora(s.ejecutada)}</span>}
        <div className="ml-auto flex items-center gap-3">
          {pendientes > 0 && <span className="text-sm font-medium text-status-warning">Hay cambios sin recalcular</span>}
          {s && <a className={buttonClass("secondary")} href={new URL(`/api/simulador/simulaciones/${s.id}/excel`, API_BASE_URL).toString()}>Descargar Excel</a>}
          {puedeEditar && (
            <Button variant={pendientes > 0 ? "primary" : "secondary"} disabled={!idEsc || recalc.isPending} onClick={() => recalc.mutate()}>
              {recalc.isPending ? "Recalculando…" : "Recalcular"}
            </Button>
          )}
        </div>
      </div>
      {recalc.isError && <p className="mb-2 text-sm text-status-danger">No se pudo calcular la simulación.</p>}
      {guardar.isError && <p className="mb-2 text-sm text-status-danger">No se pudo guardar el cambio.</p>}

      {cargando && <LoadingState rows={8} />}
      {error && <ErrorState message="No se pudo calcular la simulación." onRetry={() => { base.refetch(); sim.refetch(); }} />}

      {base.data && idEsc && idSim === null && !cargando && (escs.data || !base.data.ultima) && (
        <EmptyState message="Este escenario no tiene cálculo" accion={puedeEditar ? <Button variant="primary" onClick={() => recalc.mutate()}>Recalcular</Button> : undefined} />
      )}

      {s && (
        <>
          <TiraIndicadores items={[
            { titulo: "Saldo hoy", valor: formatMoneda(usd ? s.saldoInicialUsd : s.saldoInicialArs, fmt), pie: s.fechaSaldoInicial ? `Último extracto: ${formatFecha(s.fechaSaldoInicial)}` : undefined },
            { titulo: "Saldo mínimo", valor: formatMoneda(usd ? s.saldoMinimoUsd : s.saldoMinimoArs, fmt), aviso: s.saldoMinimoUsd < 0,
              pie: dif(usd ? s.saldoMinimoUsd : s.saldoMinimoArs, anterior ? (usd ? anterior.saldoMinimoUsd : anterior.saldoMinimoArs) : undefined)
                ?? (s.banda ? `Todo mal a la vez: ${formatMoneda(usd ? s.banda.pesimista.saldoMinimoUsd : s.banda.pesimista.saldoMinimoUsd * tcHoy, fmt)} · todo bien: ${formatMoneda(usd ? s.banda.optimista.saldoMinimoUsd : s.banda.optimista.saldoMinimoUsd * tcHoy, fmt)}` : undefined) },
            { titulo: "Primer quiebre", aviso: !!s.fechaPrimerQuiebre,
              valor: s.fechaPrimerQuiebre ? formatMoneda((usd ? s.faltanteUsd : s.faltanteArs) ?? 0, fmt) : "Sin quiebre en 5 campañas",
              pie: s.fechaPrimerQuiebre ? `Quiebre el ${formatFecha(s.fechaPrimerQuiebre)}: faltan ${formatMoneda((usd ? s.faltanteUsd : s.faltanteArs) ?? 0, fmt)}` : undefined },
            { titulo: "Colchón", valor: formatMoneda(usd ? s.colchonUsd : s.colchonUsd * tcHoy, fmt), pie: usd ? undefined : `${formatMoneda(s.colchonUsd, "Dolares")} al dólar de hoy` },
          ]} />

          <div className="mt-2">
            <Tabs idBase="simulador" activa={pestana} onChange={(t) => setParam({ tab: t })} tabs={[
              { id: "resumen", label: "Resumen" }, { id: "plan", label: "Plan de campañas" }, { id: "parametros", label: "Parámetros" },
              { id: "produccion", label: "Producción" }, { id: "ingresos", label: "Ingresos y egresos" }, { id: "supuestos", label: "Supuestos a completar", aviso: cantSupuestos || undefined },
              { id: "financiamiento", label: "Financiamiento" }, { id: "riesgo", label: "Riesgo" }, { id: "inversiones", label: "Inversiones" }, { id: "sensibilidad", label: "Sensibilidad" }, { id: "oportunidades", label: "Oportunidades" }, { id: "planreal", label: "Plan vs. real" }, { id: "pasado", label: "Prueba contra el pasado" }, { id: "escenarios", label: "Escenarios" },
            ]}>
              {pestana === "resumen" && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="inline-flex items-center gap-1.5">
                      <span className="text-xs font-medium text-ink-secondary">Ver por</span>
                      <Segmentos etiqueta="Ver por" valor={verPor} onChange={(v) => setParam({ ver: v })}
                        opciones={[{ id: "campania", label: "Campaña" }, { id: "mes", label: "Mes" }, { id: "semana", label: "Semana" }]} />
                    </div>
                    <div className="inline-flex items-center gap-1.5">
                      <span className="text-xs font-medium text-ink-secondary">Moneda</span>
                      <Segmentos etiqueta="Moneda" valor={moneda} onChange={(v) => setParam({ moneda: v })}
                        opciones={[{ id: "ARS", label: "$" }, { id: "USD", label: "us$" }]} />
                    </div>
                  </div>
                  <GraficoSaldo sim={s} moneda={moneda} onPeriodo={(p) => {
                    const col = columnas(s, verPor, abiertas).find((c) => c.periodos.some((x) => x.periodo === p.periodo));
                    const fila = col && [...celdas(s, [col], moneda).entries()].sort((a, b) => a[1].valor - b[1].valor)[0];
                    if (col && fila) { const [, actividad, rubro] = fila[0].split("|"); setElegida({ col: col.clave, actividad, rubro }); }
                  }} />
                  <PlanillaFlujo sim={s} moneda={moneda} verPor={verPor} abiertas={abiertas}
                    onAbrir={(c) => setAbiertas((a) => new Set(a).add(c))}
                    onCelda={(c) => setElegida({ col: c.columna.clave, actividad: c.actividad, rubro: c.rubro })} />
                </div>
              )}

              {pestana === "parametros" && (
                <div className="space-y-3">
                  <Segmentos etiqueta="Tema" valor={tema} onChange={(t) => setParam({ tema: t })} opciones={TEMAS} />
                  {params.isLoading && <LoadingState rows={6} />}
                  {params.isError && <ErrorState message="No se pudieron cargar los parámetros." onRetry={() => params.refetch()} />}
                  {params.data && <PlanillaParametros key={tema} filas={params.data.filas} puedeEditar={puedeEditar} guardando={guardar.isPending} onGuardar={(c) => guardar.mutate(c)} />}
                </div>
              )}

              {pestana === "ingresos" && (
                <div className="space-y-3">
                  <div className="inline-flex items-center gap-1.5">
                    <span className="text-xs font-medium text-ink-secondary">Moneda</span>
                    <Segmentos etiqueta="Moneda" valor={moneda} onChange={(v) => setParam({ moneda: v })}
                      opciones={[{ id: "ARS", label: "$" }, { id: "USD", label: "us$" }]} />
                  </div>
                  <IngresosEgresos sim={s} moneda={moneda} />
                </div>
              )}

              {pestana === "produccion" && <div className="pt-3"><Produccion parametros={s.parametros} rodeo={s.rodeo} /></div>}

              {pestana === "supuestos" && (
                <div className="pt-3">
                  {supuestos.isLoading && <LoadingState rows={4} />}
                  {supuestos.isError && <ErrorState message="No se pudo cargar el detalle." onRetry={() => supuestos.refetch()} />}
                  {supuestos.data && <Supuestos items={supuestos.data} onIrATema={(t) => setParam({ tab: "parametros", tema: t })} />}
                </div>
              )}
              {pestana === "financiamiento" && idSim !== null && idEsc && (
                <div className="pt-3">
                  <Financiamiento idSim={idSim} idEsc={idEsc} esBase={esBase} puedeEditar={puedeEditar} onCambio={() => marcarPendientes(pendientes + 1)} />
                </div>
              )}

              {pestana === "riesgo" && idEsc && (
                <div className="pt-3">
                  <Riesgo idEsc={idEsc} esBase={esBase} puedeEditar={puedeEditar} onCambio={() => marcarPendientes(pendientes + 1)} />
                </div>
              )}

              {pestana === "plan" && idEsc && (
                <div className="pt-3">
                  <PlanCampanias idEsc={idEsc} esBase={esBase} puedeEditar={puedeEditar} onCambio={() => marcarPendientes(pendientes + 1)} />
                </div>
              )}

              {pestana === "inversiones" && idEsc && (
                <div className="pt-3">
                  <Inversiones idEsc={idEsc} esBase={esBase} puedeEditar={puedeEditar} onCambio={() => marcarPendientes(pendientes + 1)} />
                </div>
              )}

              {pestana === "pasado" && <div className="pt-3"><Backtest puedeEditar={puedeEditar} /></div>}

              {pestana === "planreal" && idEsc && <div className="pt-3"><PlanReal idEsc={idEsc} /></div>}

              {pestana === "sensibilidad" && idSim !== null && <div className="pt-3"><Sensibilidad idSim={idSim} /></div>}
              {pestana === "oportunidades" && idSim !== null && <div className="pt-3"><Oportunidades idSim={idSim} onIrASupuestos={() => setParam({ tab: "parametros", tema: "oportunidades" })} /></div>}

              {pestana === "escenarios" && (
                <div className="pt-3">
                  {escs.isLoading && <LoadingState rows={4} />}
                  {escs.isError && <ErrorState message="No se pudieron cargar los escenarios." onRetry={() => escs.refetch()} />}
                  {escs.data && idEsc && <Escenarios escenarios={escs.data} actual={idEsc} onElegir={elegirEsc} />}
                </div>
              )}
            </Tabs>
          </div>
        </>
      )}

      <SideDrawer open={eleccion !== null} onClose={() => setElegida(null)} maxWidthClass="max-w-lg"
        title={eleccion ? `${eleccion.rubro} · ${eleccion.columna.periodos.length === 1 ? tituloPeriodo(eleccion.columna.periodos[0]) : eleccion.columna.titulo}` : ""}>
        {eleccion && s && (
          <>
            <DetalleCelda sim={s} eleccion={eleccion} moneda={moneda} puedeEditar={puedeEditar} guardando={guardar.isPending} onGuardar={(c) => guardar.mutate([c])} />
            {pendientes > 0 && puedeEditar && (
              <div className="sticky bottom-0 flex items-center justify-between gap-2 border-t border-border bg-surface px-4 py-3">
                <span className="text-sm font-medium text-status-warning">Hay cambios sin recalcular</span>
                <Button variant="primary" disabled={recalc.isPending} onClick={() => recalc.mutate()}>{recalc.isPending ? "Recalculando…" : "Recalcular"}</Button>
              </div>
            )}
          </>
        )}
      </SideDrawer>
      <SideDrawer open={formEsc !== null} onClose={() => { setFormEsc(null); accionEsc.reset(); }} maxWidthClass="max-w-md"
        title={formEsc?.modo === "nuevo" ? "Nuevo escenario" : formEsc?.modo === "renombrar" ? "Renombrar escenario" : "Dar de baja el escenario"}>
        {formEsc && (
          <form className="space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); accionEsc.mutate(formEsc); }}>
            {formEsc.modo === "baja" ? (
              <p className="text-sm">Se da de baja <span className="font-medium">{formEsc.nombre}</span> con sus cambios. El Base no se toca.</p>
            ) : (
              <>
                {formEsc.modo === "nuevo" && <p className="text-sm text-ink-secondary">Sale de {escActual?.nombre ?? "Base"}: arranca con sus mismos datos y se cambian en la pestaña Parámetros.</p>}
                <label className="block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-secondary">Nombre</span>
                  <input className="w-full rounded-md border border-border bg-surface px-2 py-1 text-sm" value={formEsc.nombre} maxLength={100} required autoFocus
                    onChange={(e) => setFormEsc({ ...formEsc, nombre: e.target.value })} />
                </label>
                <label className="block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-secondary">Descripción (opcional)</span>
                  <textarea className="w-full rounded-md border border-border bg-surface px-2 py-1 text-sm" rows={3} value={formEsc.descripcion} maxLength={500}
                    onChange={(e) => setFormEsc({ ...formEsc, descripcion: e.target.value })} />
                </label>
              </>
            )}
            {accionEsc.isError && <p className="text-sm text-status-danger">{accionEsc.error instanceof ApiError && accionEsc.error.status === 422 ? accionEsc.error.message : "No se pudo guardar."}</p>}
            <div className="flex justify-end gap-2">
              <Button variant="secondary" type="button" onClick={() => setFormEsc(null)}>Cancelar</Button>
              <Button variant={formEsc.modo === "baja" ? "danger" : "primary"} type="submit" disabled={accionEsc.isPending || (formEsc.modo !== "baja" && !formEsc.nombre.trim())}>
                {accionEsc.isPending ? "Guardando…" : formEsc.modo === "baja" ? "Dar de baja" : "Guardar"}
              </Button>
            </div>
          </form>
        )}
      </SideDrawer>
    </main>
  );
}
