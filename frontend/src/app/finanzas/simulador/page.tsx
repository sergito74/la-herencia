"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { DetalleCelda } from "@/components/simulador/DetalleCelda";
import { GraficoSaldo } from "@/components/simulador/GraficoSaldo";
import { PlanillaFlujo, type CeldaElegida } from "@/components/simulador/PlanillaFlujo";
import { PlanillaParametros } from "@/components/simulador/PlanillaParametros";
import { IngresosEgresos } from "@/components/simulador/IngresosEgresos";
import { Produccion } from "@/components/simulador/Produccion";
import { Supuestos } from "@/components/simulador/Supuestos";
import { celdas, columnas, tituloPeriodo, type Moneda, type VerPor } from "@/components/simulador/datos";
import { Button } from "@/components/ui/Button";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { Tabs } from "@/components/ui/Tabs";
import { TiraIndicadores } from "@/components/ui/TiraIndicadores";
import { formatFecha, formatFechaHora, formatMoneda, type MonedaFormato } from "@/lib/format";
import {
  escenarioBase, guardarParametros, obtenerSimulacion, parametrosEscenario, recalcular, supuestosSimulacion,
  type CambioParametro, type Simulacion,
} from "@/services/simuladorApi";

type Pestana = "resumen" | "parametros" | "produccion" | "ingresos" | "supuestos";
type Tema = "agricultura" | "hacienda" | "precios" | "gastos";
const TEMAS: { id: Tema; label: string }[] = [
  { id: "agricultura", label: "Agricultura" }, { id: "hacienda", label: "Hacienda" },
  { id: "precios", label: "Precios y tipo de cambio" }, { id: "gastos", label: "Gastos" },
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

  const base = useQuery({ queryKey: ["simulador-base"], queryFn: escenarioBase, staleTime: 5 * 60_000 });
  const idEsc = base.data?.id;
  const [idSim, setIdSim] = useState<number | null>(null);
  useEffect(() => { if (base.data?.ultima && idSim === null) setIdSim(base.data.ultima.id); }, [base.data, idSim]);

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

  const [anterior, setAnterior] = useState<Simulacion | null>(null);
  const recalc = useMutation({
    mutationFn: () => recalcular(idEsc!),
    onSuccess: (r) => {
      setAnterior(sim.data ?? null);
      setIdSim(r.idSimulacion);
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
  const dif = (nuevo: number, viejo: number | undefined) => {
    if (viejo === undefined || Math.abs(nuevo - viejo) < 0.5) return null;
    return `${nuevo > viejo ? "+ " : "- "}${formatMoneda(Math.abs(nuevo - viejo), fmt)} contra la anterior`;
  };
  const cargando = base.isLoading || (idSim !== null && sim.isLoading);
  const error = base.isError || sim.isError;
  const cantSupuestos = supuestos.data?.length ?? 0;

  return (
    <main className="mx-auto max-w-none px-6 py-3">
      <PageHeader titulo="Simulador" ayuda="Saldo de caja proyectado desde el saldo real de hoy, con lo que ya está comprometido y lo que se supone que va a pasar." />

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <span className="font-medium">{base.data?.nombre ?? "Base"}</span>
        {s && <span className="text-sm text-ink-secondary">Simulación del {formatFechaHora(s.ejecutada)}</span>}
        <div className="ml-auto flex items-center gap-3">
          {pendientes > 0 && <span className="text-sm font-medium text-status-warning">Hay cambios sin recalcular</span>}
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

      {base.data && !base.data.ultima && !cargando && (
        <EmptyState message="Este escenario no tiene cálculo" accion={puedeEditar ? <Button variant="primary" onClick={() => recalc.mutate()}>Recalcular</Button> : undefined} />
      )}

      {s && (
        <>
          <TiraIndicadores items={[
            { titulo: "Saldo hoy", valor: formatMoneda(usd ? s.saldoInicialUsd : s.saldoInicialArs, fmt), pie: s.fechaSaldoInicial ? `Último extracto: ${formatFecha(s.fechaSaldoInicial)}` : undefined },
            { titulo: "Saldo mínimo", valor: formatMoneda(usd ? s.saldoMinimoUsd : s.saldoMinimoArs, fmt), aviso: s.saldoMinimoUsd < 0,
              pie: dif(usd ? s.saldoMinimoUsd : s.saldoMinimoArs, anterior ? (usd ? anterior.saldoMinimoUsd : anterior.saldoMinimoArs) : undefined) ?? undefined },
            { titulo: "Primer quiebre", aviso: !!s.fechaPrimerQuiebre,
              valor: s.fechaPrimerQuiebre ? formatMoneda((usd ? s.faltanteUsd : s.faltanteArs) ?? 0, fmt) : "Sin quiebre en 5 campañas",
              pie: s.fechaPrimerQuiebre ? `Quiebre el ${formatFecha(s.fechaPrimerQuiebre)}: faltan ${formatMoneda((usd ? s.faltanteUsd : s.faltanteArs) ?? 0, fmt)}` : undefined },
            { titulo: "Colchón", valor: "$ 5.000.000", pie: `≈ ${formatMoneda(s.colchonUsd, "Dolares")} al TC de hoy` },
          ]} />

          <div className="mt-4">
            <Tabs idBase="simulador" activa={pestana} onChange={(t) => setParam({ tab: t })} tabs={[
              { id: "resumen", label: "Resumen" }, { id: "parametros", label: "Parámetros" },
              { id: "produccion", label: "Producción" }, { id: "ingresos", label: "Ingresos y egresos" }, { id: "supuestos", label: "Supuestos a completar", aviso: cantSupuestos || undefined },
            ]}>
              {pestana === "resumen" && (
                <div className="space-y-4 pt-3">
                  <div className="flex flex-wrap items-end gap-6">
                    <div>
                      <span className="mb-1 block text-xs font-medium text-ink-secondary">Ver por</span>
                      <Segmentos etiqueta="Ver por" valor={verPor} onChange={(v) => setParam({ ver: v })}
                        opciones={[{ id: "campania", label: "Campaña" }, { id: "mes", label: "Mes" }, { id: "semana", label: "Semana" }]} />
                    </div>
                    <div>
                      <span className="mb-1 block text-xs font-medium text-ink-secondary">Moneda</span>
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
                <div className="space-y-3 pt-3">
                  <Segmentos etiqueta="Tema" valor={tema} onChange={(t) => setParam({ tema: t })} opciones={TEMAS} />
                  {params.isLoading && <LoadingState rows={6} />}
                  {params.isError && <ErrorState message="No se pudieron cargar los parámetros." onRetry={() => params.refetch()} />}
                  {params.data && <PlanillaParametros key={tema} filas={params.data.filas} puedeEditar={puedeEditar} guardando={guardar.isPending} onGuardar={(c) => guardar.mutate(c)} />}
                </div>
              )}

              {pestana === "ingresos" && (
                <div className="space-y-3 pt-3">
                  <div>
                    <span className="mb-1 block text-xs font-medium text-ink-secondary">Moneda</span>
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
    </main>
  );
}
