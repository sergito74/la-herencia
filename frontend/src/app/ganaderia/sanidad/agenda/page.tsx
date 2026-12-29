"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { DialogoCierreCampania } from "@/components/ganaderia/agenda/DialogoCierreCampania";
import { FormularioAplicacionSanitaria } from "@/components/ganaderia/agenda/FormularioAplicacionSanitaria";
import { BadgeEstado } from "@/components/ganaderia/agenda/BadgeEstado";
import { DialogoCierreTrabajo } from "@/components/ganaderia/agenda/DialogoCierreTrabajo";
import { DialogoReprogramar } from "@/components/ganaderia/agenda/DialogoReprogramar";
import { TarjetaTarea } from "@/components/ganaderia/agenda/TarjetaTarea";
import { NumberInput } from "@/components/ui/NumberInput";
import { PageHeader } from "@/components/ui/PageHeader";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  agregarNecesidadTarea, anularTareaAgenda, cambiarEstadoTarea, cerrarSeguimientoTarea, crearTareaAgenda,
  editarTareaAgenda, fetchAgenda, fetchCategoriasHacienda, fetchEstablecimientos, fetchTareaAgenda, fetchTrabajos,
  quitarNecesidadTarea, type AgendaFiltros, type EstadoTarea, type TareaAgenda, type TipoRecorrido,
} from "@/services/ganaderiaApi";

const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const btnPrimario = "inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm";
const btnSecundario = "h-8 rounded-md border border-border px-3 text-sm text-ink-primary disabled:opacity-50";

const ejercicioActual = () => {
  const h = new Date();
  return h.getMonth() >= 3 ? h.getFullYear() : h.getFullYear() - 1;
};

const RECORRIDOS: { id: TipoRecorrido; label: string; disponible: boolean }[] = [
  { id: "trabajo", label: "Trabajo veterinario", disponible: true },
  { id: "destete", label: "Destete", disponible: true },
  { id: "aplicacion", label: "Aplicación sanitaria", disponible: true },
  { id: "campania", label: "Campaña oficial", disponible: true },
];

const EVENTOS: Record<string, string> = {
  estado: "Cambio de estado", reprograma: "Reprogramación", cierre: "Realización registrada", nota: "Nota",
};

const limpiarNotaNegocio = (nota?: string | null) => {
  if (!nota) return "";
  return nota
    .replace(/\s*\(Id=[0-9.,/\s-]+(?:;\s*)?/gi, (m) => (m.includes(";") ? " (" : ""))
    .replace(/\bId=[0-9.,/\s-]+\b/gi, "")
    .replace(/\(\s*\)/g, "")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([·|])/g, " $1")
    .trim();
};

const ESTADOS_FILTRO: { id: EstadoTarea | ""; label: string }[] = [
  { id: "", label: "Todos los estados" },
  { id: "prevista", label: "Previstas" },
  { id: "validada", label: "Validadas" },
  { id: "aprobada", label: "Aprobadas" },
  { id: "reprogramada", label: "Reprogramadas" },
  { id: "pendiente", label: "Pendientes" },
  { id: "hecha", label: "Hechas" },
];

/** 053 US1: agenda sanitaria 2027 — planificación sobre Sanidad (052). Recorrido P1 «trabajo veterinario». */
export default function AgendaSanitariaPage() {
  const { usuario } = useAuth();
  const rol = usuario?.rol;
  const esAdmin = rol === "Administrador";
  const puedeCargar = rol === "Administrador" || rol === "Campo";
  // 053: la validación clínica (→ validada) es del veterinario o del admin, no de la carga de campo.
  const puedeValidar = rol === "Administrador" || rol === "Veterinario";
  // TB10 (decisión Sergio 03/12/2026): Veterinario también puede proponer/editar/reprogramar el plan.
  const puedeEditarPlan = puedeCargar || puedeValidar;
  const ejercicioInicial = Math.max(2027, ejercicioActual());
  const [ejercicio, setEjercicio] = useState(ejercicioInicial);
  const [estado, setEstado] = useState<EstadoTarea | "">("");
  const [alta, setAlta] = useState(false);
  const [detalleId, setDetalleId] = useState<number | null>(null);
  useEffect(() => {
    const id = Number(new URLSearchParams(window.location.search).get("tarea"));
    if (Number.isSafeInteger(id) && id > 0) setDetalleId(id);
  }, []);

  const filtros: AgendaFiltros = { ejercicio, estado: estado || undefined };
  const agendaQ = useQuery({
    queryKey: ["agenda", ejercicio, estado],
    queryFn: () => fetchAgenda(filtros),
  });

  return (
    <main className="mx-auto max-w-none space-y-3 px-4 py-2">
      <PageHeader titulo="Agenda sanitaria" />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="flex items-center gap-2 text-sm">
          Ejercicio
          <select className="h-8 rounded-md border border-border bg-surface px-2"
            value={ejercicio} onChange={(e) => setEjercicio(Number(e.target.value))}>
            {[ejercicioInicial - 1, ejercicioInicial, ejercicioInicial + 1].map((anio) => (
              <option key={anio} value={anio}>{anio}</option>
            ))}
          </select>
        </label>
        <select className="h-8 rounded-md border border-border bg-surface px-2 text-sm" value={estado}
          onChange={(e) => setEstado(e.target.value as EstadoTarea | "")}>
          {ESTADOS_FILTRO.map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}
        </select>
        {puedeEditarPlan && (
          <button type="button" className={btnPrimario} onClick={() => setAlta(true)}>Nueva tarea</button>
        )}
      </div>

      {agendaQ.isLoading ? <LoadingState />
        : agendaQ.isError ? <ErrorState message="No se pudo cargar la agenda." onRetry={() => agendaQ.refetch()} />
        : (
          <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
            <div className="space-y-2">
              {(agendaQ.data?.items ?? []).length === 0 ? (
                <p className="text-sm text-ink-secondary">No hay tareas en la agenda para este filtro.</p>
              ) : (
                agendaQ.data!.items.map((t) => (
                  <TarjetaTarea key={t.idTarea} tarea={t} onAbrir={(x) => setDetalleId(x.idTarea)} />
                ))
              )}
            </div>
            <PanelRecordatorios recordatorios={agendaQ.data?.recordatorios ?? []}
              onAbrir={(id) => setDetalleId(id)} />
          </div>
        )}

      {alta && <FormularioTarea ejercicio={ejercicio} tarea={null} onCerrar={() => setAlta(false)} />}
      {detalleId !== null && (
        <DetalleTarea idTarea={detalleId} esAdmin={esAdmin} puedeCargar={puedeCargar} puedeValidar={puedeValidar}
          onCerrar={() => setDetalleId(null)} />
      )}
    </main>
  );
}

// -------------------------------------------------------------------- Recordatorios (FR-014)
function PanelRecordatorios({ recordatorios, onAbrir }: {
  recordatorios: { idTarea: number; titulo: string; fechaProgramada: string | null; responsable: string; atrasada: boolean }[];
  onAbrir: (id: number) => void;
}) {
  return (
    <aside className="space-y-2 rounded-md border border-border p-3">
      <h2 className="text-sm font-semibold">Recordatorios</h2>
      {recordatorios.length === 0 ? (
        <p className="text-xs text-ink-secondary">Sin tareas pendientes con recordatorio.</p>
      ) : (
        <ul className="space-y-2">
          {recordatorios.map((r) => (
            <li key={r.idTarea}>
              <button type="button" onClick={() => onAbrir(r.idTarea)}
                className={`w-full rounded-md border p-2 text-left text-xs hover:border-finance ${
                  r.atrasada ? "border-status-danger bg-surface" : "border-border"}`}>
                <p className="font-medium">{r.titulo}</p>
                <p className="text-ink-secondary">
                  {r.fechaProgramada ? formatFecha(r.fechaProgramada) : "Sin fecha"} · {r.responsable}
                  {r.atrasada && <span className="ml-1 font-medium text-status-danger">· atrasada</span>}
                </p>
              </button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}

// -------------------------------------------------------------------- Alta / edición de tarea
function FormularioTarea({ ejercicio, tarea, onCerrar }: {
  ejercicio: number; tarea: TareaAgenda | null; onCerrar: () => void;
}) {
  const qc = useQueryClient();
  const catsQ = useQuery({ queryKey: ["sanidad", "categorias"], queryFn: fetchCategoriasHacienda });
  const estsQ = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos });
  const trabajosQ = useQuery({ queryKey: ["sanidad", "trabajos"], queryFn: fetchTrabajos });

  const [tipoRecorrido, setTipoRecorrido] = useState<TipoRecorrido>(tarea?.tipoRecorrido ?? "trabajo");
  const [subtipoTrabajo, setSubtipoTrabajo] = useState(tarea?.subtipoTrabajo ?? "");
  const [titulo, setTitulo] = useState(tarea?.titulo ?? "");
  const [alcance, setAlcance] = useState<"propia" | "terceros">(tarea?.alcance ?? "propia");
  const [establecimiento, setEstablecimiento] = useState<number | null>(tarea?.idEstablecimiento ?? null);
  const [categoria, setCategoria] = useState<number | null>(tarea?.idCategoria ?? null);
  const [cabezas, setCabezas] = useState<number | null>(tarea?.cabezas ?? null);
  const [instalaciones, setInstalaciones] = useState(tarea?.instalaciones ?? "");
  const [ventanaDesde, setVentanaDesde] = useState(tarea?.ventanaOficialDesde ?? "");
  const [ventanaHasta, setVentanaHasta] = useState(tarea?.ventanaOficialHasta ?? "");
  const [fechaPrimerMovimiento, setFechaPrimerMovimiento] = useState(tarea?.fechaPrimerMovimiento ?? "");
  const [fechaProgramada, setFechaProgramada] = useState(tarea?.fechaProgramada ?? "");
  const [responsable, setResponsable] = useState(tarea?.responsable ?? "");
  const [recordatorioDias, setRecordatorioDias] = useState<number | null>(tarea?.recordatorioDias ?? 15);
  const [nota, setNota] = useState(tarea?.nota ?? "");
  const [mensaje, setMensaje] = useState<string | null>(null);

  const subtipos = trabajosQ.data?.tipos ?? [];

  const guardar = useMutation({
    mutationFn: () => {
      const body = {
        tipoRecorrido,
        subtipoTrabajo: tipoRecorrido === "trabajo" ? (subtipoTrabajo || null) : null,
        titulo: titulo.trim(),
        alcance,
        idContactoDueno: alcance === "terceros" ? tarea?.idContactoDueno ?? null : null,
        establecimiento,
        categoria,
        cabezas,
        instalaciones: instalaciones.trim() || null,
        ejercicio,
        fechaProgramada: fechaProgramada || null,
        ventanaOficialDesde: tipoRecorrido === "campania" ? ventanaDesde || null : null,
        ventanaOficialHasta: tipoRecorrido === "campania" ? ventanaHasta || null : null,
        fechaPrimerMovimiento: tipoRecorrido === "destete" ? fechaPrimerMovimiento || null : null,
        responsable: responsable.trim(),
        recordatorioDias,
        nota: nota.trim() || null,
      };
      return tarea ? editarTareaAgenda(tarea.idTarea, body) : crearTareaAgenda(body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["agenda"] });
      onCerrar();
    },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo guardar la tarea."),
  });

  const faltaSubtipo = tipoRecorrido === "trabajo" && !subtipoTrabajo;
  const falta = !titulo.trim() || !responsable.trim() || faltaSubtipo;

  return (
    <SideDrawer open title={tarea ? `Editar: ${tarea.titulo}` : "Nueva tarea de agenda"}
      maxWidthClass="max-w-2xl" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMensaje(null); guardar.mutate(); }}>
        <label className="block text-sm">Tipo de tarea
          <select className={inputCls} value={tipoRecorrido}
            onChange={(e) => setTipoRecorrido(e.target.value as TipoRecorrido)}>
            {RECORRIDOS.map((r) => (
              <option key={r.id} value={r.id} disabled={!r.disponible}>{r.label}</option>
            ))}
          </select>
        </label>
        {tipoRecorrido === "trabajo" && (
          <label className="block text-sm">Trabajo veterinario
            <select className={inputCls} value={subtipoTrabajo} onChange={(e) => setSubtipoTrabajo(e.target.value)}>
              <option value="">Elegí el trabajo…</option>
              {subtipos.map((s) => <option key={s} value={s}>{s === "RevisiónToros" ? "Revisación de toros" : s}</option>)}
            </select>
          </label>
        )}
        <label className="block text-sm">Título
          <input className={inputCls} value={titulo} maxLength={120} onChange={(e) => setTitulo(e.target.value)}
            placeholder="Ej.: Revisación de toros" required /></label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm">Hacienda
            <select className={inputCls} value={alcance}
              onChange={(e) => setAlcance(e.target.value as "propia" | "terceros")}>
              <option value="propia">Propia (La Herencia)</option>
              <option value="terceros" disabled={!tarea?.idContactoDueno}>De terceros{!tarea?.idContactoDueno && " · Próximamente"}</option>
            </select>
          </label>
          <label className="block text-sm">Establecimiento
            <select className={inputCls} value={establecimiento ?? ""}
              onChange={(e) => setEstablecimiento(e.target.value ? Number(e.target.value) : null)}>
              <option value="">Sin indicar</option>
              {(estsQ.data?.items ?? []).map((es) => <option key={es.id} value={es.id}>{es.nombre}</option>)}
            </select>
          </label>
          <label className="block text-sm">Categoría
            <select className={inputCls} value={categoria ?? ""}
              onChange={(e) => setCategoria(e.target.value ? Number(e.target.value) : null)}>
              <option value="">Sin indicar</option>
              {(catsQ.data?.items ?? []).map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
            </select>
          </label>
          <label className="block text-sm">Cabezas previstas
            <NumberInput value={cabezas} onChange={setCabezas} className={inputCls} /></label>
          <label className="block text-sm">Fecha programada
            <input type="date" className={inputCls} value={fechaProgramada}
              onChange={(e) => setFechaProgramada(e.target.value)} /></label>
          {tipoRecorrido === "campania" && <>
            <label className="block text-sm">Inicio de la ventana oficial
              <input type="date" className={inputCls} value={ventanaDesde} onChange={(e) => setVentanaDesde(e.target.value)} />
            </label>
            <label className="block text-sm">Fin de la ventana oficial
              <input type="date" className={inputCls} value={ventanaHasta} min={ventanaDesde || undefined}
                onChange={(e) => setVentanaHasta(e.target.value)} />
            </label>
          </>}
          {tipoRecorrido === "destete" && (
            <label className="block text-sm">Primer movimiento previsto
              <input type="date" className={inputCls} value={fechaPrimerMovimiento}
                onChange={(e) => setFechaPrimerMovimiento(e.target.value)} />
            </label>
          )}
          <label className="block text-sm">Recordatorio (días antes)
            <NumberInput value={recordatorioDias} onChange={setRecordatorioDias} maxDecimales={0}
              className={inputCls} /></label>
        </div>
        <label className="block text-sm">Responsable
          <input className={inputCls} value={responsable} maxLength={60}
            onChange={(e) => setResponsable(e.target.value)} required /></label>
        <label className="block text-sm">Instalaciones
          <input className={inputCls} value={instalaciones} maxLength={120}
            onChange={(e) => setInstalaciones(e.target.value)} placeholder="Manga, corral, etc." /></label>
        <label className="block text-sm">Nota
          <textarea className={`${inputCls} min-h-[3rem]`} value={nota} maxLength={300}
            onChange={(e) => setNota(e.target.value)} /></label>
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        <NotaLinea>{"No hace falta la ventana oficial 2027 para planificar: se completa al confirmar las fechas."}</NotaLinea>
        <div className="flex gap-2">
          <button type="submit" className={btnPrimario} disabled={falta || guardar.isPending}>
            {tarea ? "Guardar cambios" : "Crear tarea"}
          </button>
          <button type="button" className={btnSecundario} onClick={onCerrar}>Cancelar</button>
        </div>
      </form>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Detalle + acciones de estado
function DetalleTarea({ idTarea, esAdmin, puedeCargar, puedeValidar, onCerrar }: {
  idTarea: number; esAdmin: boolean; puedeCargar: boolean; puedeValidar: boolean; onCerrar: () => void;
}) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["agenda", "tarea", idTarea], queryFn: () => fetchTareaAgenda(idTarea) });
  const [editando, setEditando] = useState(false);
  const [reprogramando, setReprogramando] = useState(false);
  const [cerrando, setCerrando] = useState(false);
  const [mensaje, setMensaje] = useState<string | null>(null);

  const invalidar = () => {
    qc.invalidateQueries({ queryKey: ["agenda"] });
  };

  const estadoMut = useMutation({
    mutationFn: ({ estado, motivo }: { estado: EstadoTarea; motivo?: string }) =>
      cambiarEstadoTarea(idTarea, estado, motivo),
    onSuccess: invalidar,
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo cambiar el estado."),
  });
  const anularMut = useMutation({
    mutationFn: (motivo: string) => anularTareaAgenda(idTarea, motivo),
    onSuccess: () => { invalidar(); onCerrar(); },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo anular la tarea."),
  });

  const avanzar = (estado: EstadoTarea, pedirMotivo = false) => {
    setMensaje(null);
    let motivo: string | undefined;
    if (pedirMotivo) {
      const m = window.prompt("Indicá el motivo:");
      if (!m || !m.trim()) return;
      motivo = m.trim();
    }
    estadoMut.mutate({ estado, motivo });
  };

  const anular = () => {
    const m = window.prompt("Motivo de la anulación:");
    if (m && m.trim()) anularMut.mutate(m.trim());
  };

  const t = q.data;

  return (
    <SideDrawer open title={t ? t.titulo : "Tarea"} maxWidthClass="max-w-2xl" onClose={onCerrar}>
      {q.isLoading ? <LoadingState />
        : q.isError || !t ? <ErrorState message="No se pudo cargar la tarea." onRetry={() => q.refetch()} />
        : (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <BadgeEstado estado={t.estado} atrasada={t.atrasada} />
              {t.anulado && <span className="text-xs font-medium text-status-danger">Anulada</span>}
            </div>

            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
              <Dato label="Responsable" valor={t.responsable} />
              <Dato label="Hacienda" valor={t.dueno ?? (t.alcance === "propia" ? "La Herencia" : "Terceros")} />
              <Dato label="Establecimiento" valor={t.establecimiento ?? "—"} />
              <Dato label="Categoría" valor={t.categoria ?? "—"} />
              <Dato label="Cabezas" valor={t.cabezas != null ? String(t.cabezas) : "—"} />
              {t.tipoRecorrido === "destete" && <>
                {t.identificarAntesDe && <Dato label="Identificar a más tardar" valor={formatFecha(t.identificarAntesDe)} />}
                {t.fechaIdentificacion && <Dato label="Identificación realizada" valor={formatFecha(t.fechaIdentificacion)} />}
                {t.constanciaSigsa && <Dato label="Constancia SIGSA" valor={t.constanciaSigsa} />}
              </>}
              {t.ventanaOficialDesde && t.ventanaOficialHasta &&
                <Dato label="Ventana oficial" valor={`${formatFecha(t.ventanaOficialDesde)} a ${formatFecha(t.ventanaOficialHasta)}`} />}
              <Dato label="Fecha programada" valor={t.fechaProgramada ? formatFecha(t.fechaProgramada) : "Sin fecha"} />
              {t.fechaEfectiva && <Dato label="Fecha efectiva" valor={formatFecha(t.fechaEfectiva)} />}
              <Dato label="Instalaciones" valor={t.instalaciones ?? "—"} />
            </dl>

            {t.nota && (() => {
              const notaVisible = limpiarNotaNegocio(t.nota);
              const tienePendiente = /a confirmar|por ubicar/i.test(notaVisible);
              return notaVisible ? (
                <div className={`rounded-md border p-2.5 text-xs space-y-1 ${
                  tienePendiente ? "border-status-warning bg-status-warning-bg" : "border-border bg-surface-sunken/40"
                }`}>
                  <p className="font-medium text-ink-primary">
                    {tienePendiente ? "Detalle clínico · datos a confirmar / por ubicar" : "Detalle clínico y notas"}
                  </p>
                  <p className="text-ink-secondary break-words">{notaVisible}</p>
                </div>
              ) : null;
            })()}

            {!t.anulado && t.estado !== "hecha" && (() => {
              const pasos: string[] = [];
              if (!t.fechaProgramada) pasos.push("Definir fecha programada (Por ubicar)");
              if (t.tipoRecorrido === "campania" && (!t.ventanaOficialDesde || !t.ventanaOficialHasta)) {
                pasos.push("Cargar ventana oficial 2027 al publicarse");
              }
              if (t.estado === "prevista" || t.estado === "reprogramada" || t.estado === "pendiente") {
                pasos.push("Validación clínica (Veterinario o Administrador) y aprobación (Administrador)");
              } else if (t.estado === "validada") {
                pasos.push("Aprobación de recursos y prioridad (Administrador)");
              }
              return pasos.length > 0 ? (
                <div className="rounded-md border border-border bg-surface-sunken/30 p-2.5 text-xs space-y-0.5">
                  <p className="font-medium text-ink-primary">Antes de ejecutar</p>
                  <p className="text-ink-secondary">{pasos.join(" · ")}.</p>
                </div>
              ) : null;
            })()}

            {t.enlace && (
              <p className="rounded-md border border-status-success bg-status-success-bg p-2 text-sm text-status-success">
                Registro asociado en Sanidad{t.enlace.detalle ? ` · ${t.enlace.detalle}` : ""}.
              </p>
            )}

            {/* Acciones de estado según la etapa y el rol (R3) */}
            {!t.anulado && t.estado !== "hecha" && (
              <div className="flex flex-wrap gap-2 border-t border-border pt-3">
                {puedeValidar && (t.estado === "prevista" || t.estado === "reprogramada" || t.estado === "pendiente") && (
                  <button type="button" className={btnSecundario} onClick={() => avanzar("validada")}>Validar</button>
                )}
                {esAdmin && t.estado === "validada" && (
                  <button type="button" className={btnPrimario} onClick={() => avanzar("aprobada")}>Aprobar</button>
                )}
                {puedeCargar && t.estado === "aprobada" && (
                  <button type="button" className={btnPrimario} onClick={() => setCerrando(true)}>Registrar realización</button>
                )}
                {(puedeCargar || puedeValidar) && (
                  <button type="button" className={btnSecundario} onClick={() => setReprogramando(true)}>Reprogramar</button>
                )}
                {(puedeCargar || puedeValidar) && t.estado !== "prevista" && (
                  <button type="button" className={btnSecundario} onClick={() => avanzar("pendiente", true)}>
                    Volver al veterinario
                  </button>
                )}
                {(puedeCargar || puedeValidar) && t.estado !== "validada" && t.estado !== "aprobada" && (
                  <button type="button" className={btnSecundario} onClick={() => setEditando(true)}>Editar</button>
                )}
                {esAdmin && (
                  <button type="button" className="inline-flex h-8 items-center rounded-md px-3 text-sm border border-status-danger text-status-danger"
                    onClick={anular}>Anular</button>
                )}
              </div>
            )}
            {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}

            {(t.seguimientos?.length ?? 0) > 0 && (
              <Seguimientos idTarea={idTarea} seguimientos={t.seguimientos!} puedeCargar={puedeCargar}
                onCambio={invalidar} />
            )}

            <Necesidades idTarea={idTarea} necesidades={t.necesidades ?? []} puedeCargar={puedeCargar}
              onCambio={invalidar} />

            {(t.eventos?.length ?? 0) > 0 && (
              <section className="space-y-1 border-t border-border pt-3">
                <h3 className="text-sm font-semibold">Historial</h3>
                <ul className="space-y-1 text-xs text-ink-secondary">
                  {t.eventos!.map((ev, i) => (
                    <li key={i}>
                      {ev.fechaAlta ? formatFecha(ev.fechaAlta) : ""} · {EVENTOS[ev.tipo] ?? "Actualización"}
                      {ev.estadoNuevo && <span> · <BadgeEstado estado={ev.estadoNuevo} /></span>}
                      {ev.motivo ? ` · ${ev.motivo}` : ""}
                      {ev.usuario ? ` (${ev.usuario})` : ""}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}

      {editando && t && <FormularioTarea ejercicio={t.ejercicio} tarea={t} onCerrar={() => setEditando(false)} />}
      {reprogramando && t && <DialogoReprogramar tarea={t} onCerrar={() => setReprogramando(false)} />}
      {cerrando && t && (t.tipoRecorrido === "aplicacion" ? (
        <SideDrawer open title={t.titulo} maxWidthClass="max-w-2xl" onClose={() => setCerrando(false)}>
          <FormularioAplicacionSanitaria tarea={t} alCerrar={() => setCerrando(false)} />
        </SideDrawer>
      ) : t.tipoRecorrido === "campania" ? (
        <DialogoCierreCampania tarea={t} onCerrar={() => setCerrando(false)} />
      ) : <DialogoCierreTrabajo tarea={t} onCerrar={() => setCerrando(false)} />)}
    </SideDrawer>
  );
}

function Dato({ label, valor }: { label: string; valor: string }) {
  return (
    <div>
      <dt className="inline font-medium text-ink-secondary">{label}: </dt>
      <dd className="inline">{valor}</dd>
    </div>
  );
}

function Seguimientos({ idTarea, seguimientos, puedeCargar, onCambio }: {
  idTarea: number;
  seguimientos: NonNullable<TareaAgenda["seguimientos"]>;
  puedeCargar: boolean;
  onCambio: () => void;
}) {
  const cerrar = useMutation({
    mutationFn: ({ idSeguimiento, nota }: { idSeguimiento: number; nota?: string }) =>
      cerrarSeguimientoTarea(idTarea, idSeguimiento, nota),
    onSuccess: onCambio,
  });
  return (
    <section className="space-y-2 border-t border-border pt-3">
      <h3 className="text-sm font-semibold">Animales en seguimiento</h3>
      <ul className="space-y-2">
        {seguimientos.map((s) => (
          <li key={s.idSeguimiento} className="rounded-md border border-border p-2 text-sm">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium">{s.caravana}{s.cuig ? ` · ${s.cuig}` : ""}</span>
              {s.cerrado ? <span className="text-xs text-status-success">Cerrado</span>
                : puedeCargar && (
                  <button type="button" className="text-xs text-finance hover:underline"
                    onClick={() => cerrar.mutate({ idSeguimiento: s.idSeguimiento, nota: window.prompt("Nota (opcional):") || undefined })}>
                    Cerrar seguimiento
                  </button>
                )}
            </div>
            <p className="text-xs text-ink-secondary">
              {s.motivo}{s.responsable ? ` · ${s.responsable}` : ""}
              {s.fechaObjetivo ? ` · objetivo ${formatFecha(s.fechaObjetivo)}` : ""}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Necesidades({ idTarea, necesidades, puedeCargar, onCambio }: {
  idTarea: number;
  necesidades: NonNullable<TareaAgenda["necesidades"]>;
  puedeCargar: boolean;
  onCambio: () => void;
}) {
  const [concepto, setConcepto] = useState("");
  const [cantidad, setCantidad] = useState<number | null>(null);
  const [unidad, setUnidad] = useState("");

  const agregar = useMutation({
    mutationFn: () => agregarNecesidadTarea(idTarea, {
      concepto: concepto.trim(), cantidadEstimada: cantidad, unidad: unidad.trim() || null,
    }),
    onSuccess: () => { setConcepto(""); setCantidad(null); setUnidad(""); onCambio(); },
  });
  const quitar = useMutation({
    mutationFn: (idNecesidad: number) => quitarNecesidadTarea(idTarea, idNecesidad),
    onSuccess: onCambio,
  });

  return (
    <section className="space-y-2 border-t border-border pt-3">
      <h3 className="text-sm font-semibold">Necesidades previstas (presupuesto, no genera compra)</h3>
      {necesidades.length === 0 && <p className="text-xs text-ink-secondary">Sin necesidades cargadas.</p>}
      <ul className="space-y-1 text-sm">
        {necesidades.map((n) => (
          <li key={n.idNecesidad} className="flex items-center justify-between gap-2">
            <span>{n.concepto}{n.cantidadEstimada != null ? ` · ${n.cantidadEstimada} ${n.unidad ?? ""}` : ""}</span>
            {puedeCargar && (
              <button type="button" aria-label="Quitar" className="text-xs text-status-danger"
                onClick={() => quitar.mutate(n.idNecesidad)}>×</button>
            )}
          </li>
        ))}
      </ul>
      {puedeCargar && (
        <div className="grid grid-cols-[1.5fr_0.7fr_0.8fr_auto] items-end gap-2">
          <input className={inputCls} value={concepto} placeholder="Insumo o servicio"
            onChange={(e) => setConcepto(e.target.value)} />
          <NumberInput value={cantidad} onChange={setCantidad} className={inputCls} />
          <input className={inputCls} value={unidad} placeholder="Unidad" onChange={(e) => setUnidad(e.target.value)} />
          <button type="button" className={btnSecundario} disabled={!concepto.trim() || agregar.isPending}
            onClick={() => agregar.mutate()}>Agregar</button>
        </div>
      )}
    </section>
  );
}
