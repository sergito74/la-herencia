"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { Segmentos } from "@/components/ui/Segmentos";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { NumberInput } from "@/components/ui/NumberInput";
import { PageHeader } from "@/components/ui/PageHeader";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { Tabs } from "@/components/ui/Tabs";
import { formatFecha, formatMoneda, formatNumero } from "@/lib/format";
import { API_BASE_URL, ApiError } from "@/services/apiClient";
import {
  buscarProductosCatalogo, corregirCarenciaAplicacion, crearFrasco, crearObservado, crearTrabajo, fetchActas,
  fetchAplicacionesSanitarias, fetchAvisosSanitarios, fetchCategoriasHacienda, fetchEstablecimientos,
  fetchFacturasVeterinario, fetchFrascos, fetchHistorialCarencia, fetchObservados, fetchPlanSanitario,
  fetchProductosSanitarios, fetchRequerimiento, fetchTrabajos, guardarPlanSanitario, guardarProductoSanitario,
  importarActaExcel, importarActaManual, importarPlanSanitario, registrarAplicacion, urlArchivoActa,
  type ActaVacunacion, type AplicacionSanitaria, type Establecimiento, type FacturaVeterinario, type Frasco,
  type Observado, type PlanRenglon, type PlanSanitario, type PreviewActa, type PreviewPlan, type ProductoSanitario,
  type TrabajoVeterinario,
} from "@/services/ganaderiaApi";

const ejercicioActual = () => {
  const h = new Date();
  return h.getMonth() >= 3 ? h.getFullYear() : h.getFullYear() - 1;
};
const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";
const btnPrimario = "inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm";
const btnSecundario = "h-8 rounded-md border border-border px-3 text-sm text-ink-primary disabled:opacity-50";
type TabId = "productos" | "frascos" | "planreq" | "aplicaciones" | "trabajos" | "observados" | "actas" | "avisos";

const MESES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
] as const;
const TIPOS_PRODUCTO_DEFAULT = ["vacuna", "antiparasitario", "antibiótico", "otro"] as const;
const PERIODOS_CAMPANIA_DEFAULT = ["otoño", "primavera"] as const;

const nombreMes = (mes: number) => MESES[mes - 1] ?? String(mes);
const nombreProducto = (p: { producto?: string | null; nombre?: string | null }) =>
  p.producto ?? p.nombre ?? "Producto sin nombre";

/** Tabla estática (sin paginación): toda la grilla de una vez. */
function Grilla<T>({ columns, rows, keyField, vacio }: {
  columns: DataTableColumn<T>[]; rows: T[]; keyField: (r: T) => string | number; vacio: string;
}) {
  return <DataTable columns={columns} rows={rows} keyField={keyField} page={1}
    pageSize={Math.max(rows.length, 1)} total={rows.length} onPageChange={() => undefined} emptyMessage={vacio} />;
}

/** Selector de establecimientos por nombre (catálogo `/api/ganaderia/establecimientos`, sin ids visibles). */
function SelectorEstablecimiento({
  valor,
  establecimientos,
  cargando,
  error,
  onReintentar,
  onChange,
}: {
  valor: number | null;
  establecimientos: Establecimiento[];
  cargando: boolean;
  error: boolean;
  onReintentar: () => void;
  onChange: (id: number | null) => void;
}) {
  return (
    <label className="block text-sm">Establecimiento
      <select
        className={inputCls}
        value={valor ?? ""}
        disabled={cargando || establecimientos.length === 0}
        onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      >
        {establecimientos.length === 0 ? (
          <option value="">
            {cargando ? "Cargando establecimientos…" : "Sin establecimientos disponibles"}
          </option>
        ) : (
          establecimientos.map((est) => (
            <option key={est.id} value={est.id}>{est.nombre}</option>
          ))
        )}
      </select>
      {error && (
        <span className="mt-1 flex items-center gap-2 text-xs text-status-danger">
          No se pudieron cargar los establecimientos.
          <button type="button" className="text-finance underline" onClick={onReintentar}>Reintentar</button>
        </span>
      )}
    </label>
  );
}

/** 052 US4: sanidad animal (plan, frascos, aplicaciones que descuentan stock, trabajos del veterinario y actas). */
export default function SanidadPage() {
  const { usuario } = useAuth();
  const rol: string | undefined = usuario?.rol;
  const esAdmin = rol === "Administrador";
  const puedeCargarSanidad = rol === "Administrador" || rol === "Campo" || rol === "Veterinario";
  const [tab, setTab] = useState<TabId>("avisos");
  const [ejercicio] = useState(ejercicioActual());
  const avisosQ = useQuery({ queryKey: ["sanidad", "avisos", ejercicio], queryFn: () => fetchAvisosSanitarios(ejercicio) });

  const tabs: { id: TabId; label: string; aviso?: number }[] = [
    { id: "avisos", label: "Avisos", aviso: avisosQ.data?.avisos.length },
    { id: "planreq", label: "Plan y requerimiento" },
    { id: "aplicaciones", label: "Aplicaciones" },
    { id: "frascos", label: "Frascos" },
    { id: "productos", label: "Productos" },
    { id: "trabajos", label: "Trabajos" },
    { id: "observados", label: "Observados" },
    { id: "actas", label: "Actas" },
  ];

  return (
    <main className="mx-auto max-w-none space-y-3 px-4 py-2">
      <PageHeader titulo="Sanidad animal" ayuda={
        "Plan sanitario, frascos y aplicaciones que descuentan el stock de insumos (centro Ganadería), trabajos del "
        + "veterinario, animales observados y actas de vacunación. Las aplicaciones a hacienda de terceros no "
        + "descuentan stock."} />
      <Tabs tabs={tabs} activa={tab} onChange={setTab} idBase="sanidad">
        {tab === "avisos" && (
          avisosQ.isLoading ? <LoadingState />
          : avisosQ.isError ? <ErrorState message="No se pudieron cargar los avisos." onRetry={() => avisosQ.refetch()} />
          : <TabAvisos avisos={avisosQ.data?.avisos ?? []} />)}
        {tab === "planreq" && <TabPlanRequerimiento ejercicio={ejercicio} esAdmin={esAdmin} />}
        {tab === "aplicaciones" && <TabAplicaciones puedeRegistrar={puedeCargarSanidad} esAdmin={esAdmin} />}
        {tab === "frascos" && <TabFrascos puedeCargar={puedeCargarSanidad} />}
        {tab === "productos" && <TabProductos esAdmin={esAdmin} />}
        {tab === "trabajos" && <TabTrabajos puedeCargar={puedeCargarSanidad} />}
        {tab === "observados" && <TabObservados puedeCargar={puedeCargarSanidad} />}
        {tab === "actas" && <TabActas esAdmin={esAdmin} ejercicio={ejercicio} />}
      </Tabs>
    </main>
  );
}

// -------------------------------------------------------------------- Avisos
function TabAvisos({ avisos }: { avisos: { tipo: string; texto: string }[] }) {
  if (avisos.length === 0) return <p className="text-sm text-ink-secondary">No hay avisos de sanidad.</p>;
  return (
    <ul className="space-y-2">
      {avisos.map((a, i) => (
        <li key={i} className="rounded-md border border-status-warning bg-status-warning-bg p-2 text-sm">{a.texto}</li>
      ))}
    </ul>
  );
}

// -------------------------------------------------------------------- Plan y requerimiento
function TabPlanRequerimiento({ ejercicio, esAdmin }: { ejercicio: number; esAdmin: boolean }) {
  const reqQ = useQuery({ queryKey: ["sanidad", "requerimiento", ejercicio], queryFn: () => fetchRequerimiento(ejercicio) });
  const planQ = useQuery({
    queryKey: ["sanidad", "plan", ejercicio],
    queryFn: () => fetchPlanSanitario(ejercicio),
    enabled: esAdmin,
  });
  const [editandoPlan, setEditandoPlan] = useState(false);
  const [importandoPlan, setImportandoPlan] = useState(false);

  if (reqQ.isLoading) return <LoadingState />;
  if (reqQ.isError) return <ErrorState message="No se pudo calcular el requerimiento." onRetry={() => reqQ.refetch()} />;
  const d = reqQ.data!;
  const columnasReq: DataTableColumn<typeof d.renglones[number]>[] = [
    { key: "producto", header: "Producto", render: (r) => r.producto ?? "—" },
    { key: "necesarias", header: "Dosis necesarias", numeric: true, render: (r) => `${formatNumero(r.dosisNecesarias, { max: 2 })} ${r.unidadDosis ?? ""}` },
    { key: "disp", header: "Disponibles", numeric: true, render: (r) => formatNumero(r.dosisDisponibles, { max: 2 }) },
    { key: "falta", header: "Faltante", numeric: true, render: (r) => (r.faltante > 0 ? <span className="text-status-danger">{formatNumero(r.faltante, { max: 2 })}</span> : "—") },
  ];
  const columnasPlan: DataTableColumn<PlanRenglon>[] = [
    { key: "mes", header: "Mes", render: (r) => nombreMes(r.mes) },
    { key: "categoria", header: "Categoría", render: (r) => r.categoria ?? "—" },
    { key: "producto", header: "Producto", render: (r) => r.producto ?? "—" },
    { key: "dosis", header: "Dosis por cabeza", numeric: true, render: (r) => formatNumero(r.dosisPorCabeza, { max: 3 }) },
    { key: "obligatoria", header: "Obligatoria", render: (r) => (r.obligatoria ? "Sí" : "No") },
  ];

  return (
    <div className="space-y-3">
      <div className="space-y-3">
        <p className="text-sm text-ink-secondary">
          Ejercicio {d.ejercicio}{d.campania ? ` · campaña de ${d.campania}` : ""}. Dosis necesarias = cabezas propias ×
          dosis del plan, menos las dosis en frascos no vencidos.
        </p>
        {d.aviso && <div className="rounded-md border border-status-warning bg-status-warning-bg p-2 text-sm">{d.aviso}</div>}
        <Grilla columns={columnasReq} rows={d.renglones} keyField={(r) => r.idProducto}
          vacio="No hay plan sanitario cargado para calcular el requerimiento." />
      </div>

      {esAdmin && (
        <section className="space-y-3 border-t border-border pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold">Plan sanitario y campañas oficiales</h2>
            <div className="flex gap-2">
              <button type="button" className={btnPrimario} disabled={!planQ.data}
                onClick={() => setEditandoPlan(true)}>Editar plan</button>
              <button type="button" className={btnSecundario}
                onClick={() => setImportandoPlan(true)}>Importar plan (Excel)</button>
            </div>
          </div>
          {planQ.isLoading ? <LoadingState />
            : planQ.isError ? <ErrorState message="No se pudo cargar el plan sanitario." onRetry={() => planQ.refetch()} />
            : planQ.data && (
              <>
                <div className="text-sm">
                  <span className="font-medium">Campañas oficiales ({planQ.data.ejercicio}): </span>
                  {(planQ.data.campanias ?? []).length === 0 ? (
                    <span className="text-ink-secondary">Sin fechas cargadas.</span>
                  ) : (
                    <span>
                      {(planQ.data.campanias ?? [])
                        .map((c) => `${c.periodo} (${formatFecha(c.desde)} al ${formatFecha(c.hasta)})`)
                        .join(" · ")}
                    </span>
                  )}
                </div>
                <Grilla
                  columns={columnasPlan}
                  rows={planQ.data.renglones ?? []}
                  keyField={(r) => r.idPlan ?? `${r.idCategoria}-${r.mes}-${r.idProducto}`}
                  vacio="No hay renglones cargados en el plan sanitario de este ejercicio."
                />
              </>
            )}
          {editandoPlan && planQ.data && (
            <EditorPlanSanitario ejercicio={ejercicio} plan={planQ.data} onCerrar={() => setEditandoPlan(false)} />
          )}
          {importandoPlan && (
            <ImportarPlanDrawer ejercicio={ejercicio} onCerrar={() => setImportandoPlan(false)} />
          )}
        </section>
      )}
    </div>
  );
}

type PlanRenglonEditable = {
  clave: number;
  idCategoria: number | null;
  mes: number;
  idProducto: number | null;
  dosisPorCabeza: number | null;
  obligatoria: boolean;
};

type CampaniaEditable = {
  clave: number;
  periodo: string;
  desde: string;
  hasta: string;
};

function EditorPlanSanitario({
  ejercicio,
  plan,
  onCerrar,
}: {
  ejercicio: number;
  plan: PlanSanitario;
  onCerrar: () => void;
}) {
  const qc = useQueryClient();
  const catsQ = useQuery({ queryKey: ["sanidad", "categorias"], queryFn: fetchCategoriasHacienda });
  const prodsQ = useQuery({ queryKey: ["sanidad", "productos"], queryFn: fetchProductosSanitarios });
  const renglonesIniciales = plan.renglones ?? [];
  const campaniasIniciales = plan.campanias ?? [];
  const seqRef = useRef(renglonesIniciales.length + campaniasIniciales.length + 1);
  const nextClave = () => ++seqRef.current;

  const periodos = plan.periodos?.length ? plan.periodos : [...PERIODOS_CAMPANIA_DEFAULT];
  const [renglones, setRenglones] = useState<PlanRenglonEditable[]>(() =>
    renglonesIniciales.map((r, idx) => ({
      clave: idx + 1,
      idCategoria: r.idCategoria,
      mes: r.mes,
      idProducto: r.idProducto,
      dosisPorCabeza: r.dosisPorCabeza,
      obligatoria: Boolean(r.obligatoria),
    })),
  );
  const [campanias, setCampanias] = useState<CampaniaEditable[]>(() =>
    campaniasIniciales.map((c, idx) => ({
      clave: renglonesIniciales.length + idx + 1,
      periodo: c.periodo,
      desde: c.desde,
      hasta: c.hasta,
    })),
  );

  const guardar = useMutation({
    mutationFn: () => guardarPlanSanitario(ejercicio, {
      renglones: renglones.map((r) => ({
        idCategoria: r.idCategoria!,
        mes: r.mes,
        idProducto: r.idProducto!,
        dosisPorCabeza: r.dosisPorCabeza!,
        obligatoria: r.obligatoria,
      })),
      campanias: campanias.map((c) => ({ periodo: c.periodo, desde: c.desde, hasta: c.hasta })),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      onCerrar();
    },
  });

  const categorias = catsQ.data?.items ?? [];
  const productos = prodsQ.data?.items ?? [];
  const renglonInvalido = renglones.some(
    (r) => !r.idCategoria || r.mes < 1 || r.mes > 12 || !r.idProducto || !r.dosisPorCabeza || r.dosisPorCabeza <= 0,
  );
  const campaniaInvalida = campanias.some((c) => !c.periodo || !c.desde || !c.hasta || c.desde > c.hasta);

  return (
    <SideDrawer open title={`Editar plan sanitario (${plan.ejercicio})`} maxWidthClass="max-w-2xl" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Campañas oficiales</h3>
            <button
              type="button"
              className="text-sm text-finance hover:underline"
              onClick={() => setCampanias((cs) => [...cs, { clave: nextClave(), periodo: periodos[0], desde: "", hasta: "" }])}
            >Agregar campaña</button>
          </div>
          {campanias.length === 0 && (
            <p className="text-xs text-ink-secondary">Sin campañas oficiales cargadas.</p>
          )}
          {campanias.map((c) => (
            <div key={c.clave} className="grid grid-cols-[1fr_1fr_1fr_auto] items-end gap-2">
              <label className="block text-xs">Período
                <select
                  className={inputCls}
                  value={c.periodo}
                  onChange={(e) => setCampanias((cs) => cs.map((x) => (x.clave === c.clave ? { ...x, periodo: e.target.value } : x)))}
                >
                  {periodos.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </label>
              <label className="block text-xs">Desde
                <input
                  type="date"
                  className={inputCls}
                  value={c.desde}
                  onChange={(e) => setCampanias((cs) => cs.map((x) => (x.clave === c.clave ? { ...x, desde: e.target.value } : x)))}
                  required
                />
              </label>
              <label className="block text-xs">Hasta
                <input
                  type="date"
                  className={inputCls}
                  value={c.hasta}
                  onChange={(e) => setCampanias((cs) => cs.map((x) => (x.clave === c.clave ? { ...x, hasta: e.target.value } : x)))}
                  required
                />
              </label>
              <button
                type="button"
                aria-label="Quitar campaña"
                className="h-8 px-2 text-sm text-status-danger"
                onClick={() => setCampanias((cs) => cs.filter((x) => x.clave !== c.clave))}
              >×</button>
            </div>
          ))}
          {campaniaInvalida && (
            <p className="text-xs text-status-danger">Completá fechas válidas en todas las campañas (desde ≤ hasta).</p>
          )}
        </section>

        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Renglones del plan</h3>
            <button
              type="button"
              className="text-sm text-finance hover:underline"
              onClick={() => setRenglones((rs) => [
                ...rs,
                {
                  clave: nextClave(),
                  idCategoria: categorias[0]?.id ?? null,
                  mes: 4,
                  idProducto: productos[0]?.idProducto ?? null,
                  dosisPorCabeza: null,
                  obligatoria: false,
                },
              ])}
            >Agregar renglón</button>
          </div>
          {renglones.length === 0 && (
            <p className="text-xs text-ink-secondary">Sin renglones en el plan.</p>
          )}
          {renglones.map((r) => (
            <div key={r.clave} className="grid grid-cols-[1.2fr_0.9fr_1.4fr_0.8fr_auto_auto] items-end gap-2">
              <label className="block text-xs">Categoría
                <select
                  className={inputCls}
                  value={r.idCategoria ?? ""}
                  onChange={(e) => setRenglones((rs) => rs.map((x) => (
                    x.clave === r.clave ? { ...x, idCategoria: e.target.value ? Number(e.target.value) : null } : x
                  )))}
                >
                  <option value="">Elegí…</option>
                  {categorias.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
                </select>
              </label>
              <label className="block text-xs">Mes
                <select
                  className={inputCls}
                  value={r.mes}
                  onChange={(e) => setRenglones((rs) => rs.map((x) => (
                    x.clave === r.clave ? { ...x, mes: Number(e.target.value) } : x
                  )))}
                >
                  {MESES.map((m, idx) => <option key={m} value={idx + 1}>{m}</option>)}
                </select>
              </label>
              <label className="block text-xs">Producto
                <select
                  className={inputCls}
                  value={r.idProducto ?? ""}
                  onChange={(e) => setRenglones((rs) => rs.map((x) => (
                    x.clave === r.clave ? { ...x, idProducto: e.target.value ? Number(e.target.value) : null } : x
                  )))}
                >
                  <option value="">Elegí…</option>
                  {productos.map((p) => (
                    <option key={p.idProducto} value={p.idProducto}>{nombreProducto(p)}</option>
                  ))}
                </select>
              </label>
              <label className="block text-xs">Dosis
                <NumberInput
                  value={r.dosisPorCabeza}
                  onChange={(v) => setRenglones((rs) => rs.map((x) => (
                    x.clave === r.clave ? { ...x, dosisPorCabeza: v } : x
                  )))}
                  maxDecimales={3}
                  className={inputCls}
                  required
                />
              </label>
              <label className="flex h-8 items-center gap-1 text-xs">
                <input
                  type="checkbox"
                  checked={r.obligatoria}
                  onChange={(e) => setRenglones((rs) => rs.map((x) => (
                    x.clave === r.clave ? { ...x, obligatoria: e.target.checked } : x
                  )))}
                />
                Oblig.
              </label>
              <button
                type="button"
                aria-label="Quitar renglón"
                className="h-8 px-2 text-sm text-status-danger"
                onClick={() => setRenglones((rs) => rs.filter((x) => x.clave !== r.clave))}
              >×</button>
            </div>
          ))}
        </section>

        {guardar.isError && (
          <p className="text-sm text-status-danger">
            {guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar el plan sanitario."}
          </p>
        )}
        <button type="submit" disabled={guardar.isPending || renglonInvalido || campaniaInvalida} className={btnPrimario}>
          Guardar plan
        </button>
      </form>
    </SideDrawer>
  );
}

type SolicitudPreviewPlan = { id: number; version: number; archivo: File };
type VistaPreviaPlan = { version: number; archivo: File; resultado: PreviewPlan };

function ImportarPlanDrawer({ ejercicio, onCerrar }: { ejercicio: number; onCerrar: () => void }) {
  const qc = useQueryClient();
  const [archivo, setArchivo] = useState<File | null>(null);
  const [vistaPrevia, setVistaPrevia] = useState<VistaPreviaPlan | null>(null);
  const [versionDatos, setVersionDatos] = useState(0);
  const [previewEnCurso, setPreviewEnCurso] = useState(false);
  const [mensaje, setMensaje] = useState<string | null>(null);

  const versionDatosRef = useRef(0);
  const secuenciaPreviewRef = useRef(0);
  const solicitudPreviewActivaRef = useRef<number | null>(null);

  const invalidarPreview = () => {
    const siguiente = versionDatosRef.current + 1;
    versionDatosRef.current = siguiente;
    solicitudPreviewActivaRef.current = null;
    setVersionDatos(siguiente);
    setPreviewEnCurso(false);
    setVistaPrevia(null);
    setMensaje(null);
  };

  const previsualizarMut = useMutation({
    mutationFn: ({ archivo: f }: SolicitudPreviewPlan) => importarPlanSanitario(ejercicio, f, false),
    onSuccess: (resultado, solicitud) => {
      if (solicitudPreviewActivaRef.current !== solicitud.id || versionDatosRef.current !== solicitud.version) return;
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setMensaje(null);
      setVistaPrevia({ version: solicitud.version, archivo: solicitud.archivo, resultado });
    },
    onError: (e, solicitud) => {
      if (solicitudPreviewActivaRef.current !== solicitud.id || versionDatosRef.current !== solicitud.version) return;
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setVistaPrevia(null);
      setMensaje(e instanceof ApiError ? e.message : "No se pudo leer el archivo del plan.");
    },
  });

  const confirmarMut = useMutation({
    mutationFn: (f: File) => importarPlanSanitario(ejercicio, f, true),
    onSuccess: () => {
      setMensaje(null);
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      onCerrar();
    },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo importar el plan."),
  });

  const vistaPreviaVigente = vistaPrevia !== null && vistaPrevia.version === versionDatos;
  const preview = vistaPreviaVigente ? vistaPrevia.resultado : null;
  const puedePrevisualizar = Boolean(archivo) && !previewEnCurso && !confirmarMut.isPending;
  const puedeConfirmar = vistaPreviaVigente && Boolean(archivo) && !previewEnCurso && !confirmarMut.isPending;

  const lanzarPreview = () => {
    if (!archivo || previewEnCurso || confirmarMut.isPending) return;
    const id = ++secuenciaPreviewRef.current;
    const version = versionDatosRef.current;
    solicitudPreviewActivaRef.current = id;
    setPreviewEnCurso(true);
    setVistaPrevia(null);
    setMensaje(null);
    previsualizarMut.mutate({ id, version, archivo });
  };

  const lanzarConfirmar = () => {
    if (!vistaPrevia || vistaPrevia.version !== versionDatosRef.current || previewEnCurso || confirmarMut.isPending) return;
    setMensaje(null);
    confirmarMut.mutate(vistaPrevia.archivo);
  };

  return (
    <SideDrawer open title="Importar plan sanitario (Excel)" onClose={onCerrar}>
      <div className="space-y-3">
        <NotaLinea>{"Subí el Excel del Plan Sanitario Valorizado. Primero se previsualiza sin grabar cambios; al confirmar se cargan únicamente las filas nuevas."}</NotaLinea>
        <label className="block text-sm">Archivo
          <input type="file" className={inputCls} accept=".xlsx"
            onChange={(e) => { setArchivo(e.target.files?.[0] ?? null); invalidarPreview(); }} /></label>
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        {preview && (
          <div className="rounded-md border border-border p-2 text-sm">
            <p>
              Nuevas: {preview.conteos.nuevos} · existentes: {preview.conteos.existentes} · incompletas: {preview.conteos.incompletos}
            </p>
            <ul className="mt-1 max-h-60 list-disc overflow-auto pl-5">
              {preview.filas.map((f) => (
                <li key={f.fila} className={f.estado === "incompleta" ? "text-status-danger" : ""}>
                  {f.categoria ?? "—"} · {f.producto ?? "—"}{f.mes ? ` (${nombreMes(f.mes)})` : ""} · {f.estado} ({f.fundamento})
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className="flex gap-2">
          <button type="button" className={btnSecundario} disabled={!puedePrevisualizar} onClick={lanzarPreview}>
            Previsualizar
          </button>
          <button type="button" className={btnPrimario} disabled={!puedeConfirmar} onClick={lanzarConfirmar}>
            Confirmar
          </button>
        </div>
      </div>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Aplicaciones
const formatFechaYHora = (iso: string) => {
  const fecha = formatFecha(iso);
  const match = iso.match(/T(\d{2}:\d{2})/);
  return match ? `${fecha} ${match[1]}` : fecha;
};

const textoPlazo = (dias: number | null) =>
  dias === null ? "Sin plazo" : `${formatNumero(dias, { max: 0 })} días`;

function TabAplicaciones({ puedeRegistrar, esAdmin }: { puedeRegistrar: boolean; esAdmin: boolean }) {
  const frascosQ = useQuery({ queryKey: ["sanidad", "frascos"], queryFn: fetchFrascos });
  const [registrando, setRegistrando] = useState(false);
  const [soloSinCarencia, setSoloSinCarencia] = useState(false);
  const [corrigiendo, setCorrigiendo] = useState<AplicacionSanitaria | null>(null);
  const [viendoHistorial, setViendoHistorial] = useState<AplicacionSanitaria | null>(null);

  const aplsQ = useQuery({
    queryKey: ["sanidad", "aplicaciones", soloSinCarencia],
    queryFn: () => fetchAplicacionesSanitarias(soloSinCarencia),
    enabled: esAdmin,
  });
  const estsQ = useQuery({
    queryKey: ["ganaderia", "establecimientos"],
    queryFn: fetchEstablecimientos,
    enabled: esAdmin,
  });

  if (frascosQ.isLoading) return <LoadingState />;
  const frascos = (frascosQ.data?.items ?? []).filter((f) => !f.anulado && f.dosisDisponibles > 0);
  const nombreEst = new Map((estsQ.data?.items ?? []).map((e) => [e.id, e.nombre]));
  const aplicaciones = aplsQ.data?.items ?? [];

  const columnasApl: DataTableColumn<AplicacionSanitaria>[] = [
    { key: "fecha", header: "Fecha", render: (a) => formatFecha(a.fecha) },
    { key: "est", header: "Establecimiento", render: (a) => nombreEst.get(a.establecimiento) ?? "—" },
    { key: "prod", header: "Producto", render: (a) => a.producto ?? "Producto sin nombre" },
    {
      key: "plazo",
      header: "Plazo de retiro",
      render: (a) => (a.sinCarencia || a.carenciaDias === null
        ? <span className="font-medium text-status-danger">Sin plazo (revisar)</span>
        : textoPlazo(a.carenciaDias)),
    },
    { key: "fuente", header: "Fuente", render: (a) => a.fuenteCarencia ?? "—" },
    {
      key: "acciones",
      header: "",
      render: (a) => (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="text-sm text-finance hover:underline"
            onClick={() => setCorrigiendo(a)}
          >
            {a.sinCarencia || a.carenciaDias === null ? "Cargar plazo" : "Corregir plazo"}
          </button>
          <button
            type="button"
            className="text-sm text-ink-secondary hover:text-finance hover:underline"
            onClick={() => setViendoHistorial(a)}
          >
            Historial
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-3">
      <div className="space-y-3">
        <NotaLinea>{"Registrar una aplicación descuenta las dosis del frasco y da de baja el stock del insumo en el centro Ganadería. La hacienda de terceros no descuenta stock. El recuento por celular está en el flujo de campo."}</NotaLinea>
        {puedeRegistrar && (
          <button type="button" className={btnPrimario} disabled={frascos.length === 0}
            onClick={() => setRegistrando(true)}>Registrar aplicación</button>
        )}
        {frascos.length === 0 && <p className="text-sm text-ink-secondary">No hay frascos con dosis disponibles.</p>}
        {registrando && <RegistrarAplicacion frascos={frascos} onCerrar={() => setRegistrando(false)} />}
      </div>

      {esAdmin && (
        <section className="space-y-3 border-t border-border pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold">Aplicaciones registradas y plazos de retiro</h2>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={soloSinCarencia}
                onChange={(e) => setSoloSinCarencia(e.target.checked)}
              />
              Solo sin plazo de retiro
            </label>
          </div>
          {aplsQ.isLoading ? <LoadingState />
            : aplsQ.isError ? (
              <ErrorState message="No se pudieron cargar las aplicaciones." onRetry={() => aplsQ.refetch()} />
            ) : (
              <Grilla
                columns={columnasApl}
                rows={aplicaciones}
                keyField={(a) => a.idAplicacion}
                vacio={soloSinCarencia
                  ? "No hay aplicaciones sin plazo de retiro registrado."
                  : "No hay aplicaciones registradas."}
              />
            )}
          {corrigiendo && (
            <CorregirCarenciaDrawer aplicacion={corrigiendo} onCerrar={() => setCorrigiendo(null)} />
          )}
          {viendoHistorial && (
            <HistorialCarenciaDrawer aplicacion={viendoHistorial} onCerrar={() => setViendoHistorial(null)} />
          )}
        </section>
      )}
    </div>
  );
}

function CorregirCarenciaDrawer({ aplicacion, onCerrar }: { aplicacion: AplicacionSanitaria; onCerrar: () => void }) {
  const qc = useQueryClient();
  const [dias, setDias] = useState<number | null>(aplicacion.carenciaDias);
  const [fuente, setFuente] = useState(aplicacion.fuenteCarencia ?? "");
  const [motivo, setMotivo] = useState("");
  const [mensaje, setMensaje] = useState<string | null>(null);

  const guardar = useMutation({
    mutationFn: () => corregirCarenciaAplicacion(aplicacion.idAplicacion, {
      carenciaDias: dias!,
      fuenteCarencia: fuente.trim(),
      motivo: motivo.trim(),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      onCerrar();
    },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo guardar la corrección."),
  });

  const invalido = dias === null || dias < 0 || !Number.isInteger(dias) || !fuente.trim() || !motivo.trim();

  return (
    <SideDrawer open title="Corregir plazo de retiro" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMensaje(null); guardar.mutate(); }}>
        <div className="rounded-md border border-border bg-surface-sunken p-2 text-sm">
          <p className="font-medium">{aplicacion.producto ?? "Producto sin nombre"} · {formatFecha(aplicacion.fecha)}</p>
          <p className="text-xs text-ink-secondary">
            Plazo actual: {textoPlazo(aplicacion.carenciaDias)} · Fuente actual: {aplicacion.fuenteCarencia ?? "—"}
          </p>
        </div>
        <label className="block text-sm">Plazo de retiro (días)
          <NumberInput
            value={dias}
            onChange={setDias}
            maxDecimales={0}
            className={inputCls}
            placeholder="0 si no tiene retiro"
            required
          />
        </label>
        <label className="block text-sm">Fuente del plazo
          <input
            className={inputCls}
            value={fuente}
            maxLength={200}
            onChange={(e) => setFuente(e.target.value)}
            placeholder="Prospecto, marbete o indicación veterinaria"
            required
          />
        </label>
        <label className="block text-sm">Motivo de la corrección
          <textarea
            className={`${inputCls} min-h-[4rem]`}
            value={motivo}
            maxLength={300}
            onChange={(e) => setMotivo(e.target.value)}
            placeholder="Indicá por qué se corrige el plazo registrado"
            required
          />
        </label>
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        <div className="flex gap-2">
          <button type="submit" className={btnPrimario} disabled={invalido || guardar.isPending}>
            Guardar corrección
          </button>
          <button type="button" className={btnSecundario} onClick={onCerrar}>Cancelar</button>
        </div>
      </form>
    </SideDrawer>
  );
}

function HistorialCarenciaDrawer({ aplicacion, onCerrar }: { aplicacion: AplicacionSanitaria; onCerrar: () => void }) {
  const histQ = useQuery({
    queryKey: ["sanidad", "aplicaciones", aplicacion.idAplicacion, "historial"],
    queryFn: () => fetchHistorialCarencia(aplicacion.idAplicacion),
  });
  const items = histQ.data?.items ?? [];

  return (
    <SideDrawer open title="Historial de cambios de plazo" onClose={onCerrar}>
      <div className="space-y-3">
        <div className="rounded-md border border-border bg-surface-sunken p-2 text-sm">
          <p className="font-medium">{aplicacion.producto ?? "Producto sin nombre"} · {formatFecha(aplicacion.fecha)}</p>
          <p className="text-xs text-ink-secondary">
            Vigente: {textoPlazo(aplicacion.carenciaDias)} · Fuente: {aplicacion.fuenteCarencia ?? "—"}
          </p>
        </div>
        {histQ.isLoading ? <LoadingState />
          : histQ.isError ? (
            <ErrorState message="No se pudo cargar el historial." onRetry={() => histQ.refetch()} />
          ) : items.length === 0 ? (
            <p className="text-sm text-ink-secondary">No hay correcciones registradas para esta aplicación.</p>
          ) : (
            <ul className="space-y-2">
              {items.map((h) => (
                <li key={h.idHistorial} className="space-y-1 rounded-md border border-border p-2 text-sm">
                  <div className="flex items-center justify-between gap-2 text-xs text-ink-secondary">
                    <span>{formatFechaYHora(h.fechaCorreccion)}</span>
                    <span>{h.usuario ?? "—"}</span>
                  </div>
                  <p className="font-medium">
                    {textoPlazo(h.carenciaDiasAnterior)} → {textoPlazo(h.carenciaDiasNueva)}
                  </p>
                  <p className="text-xs text-ink-secondary">
                    Fuente: {h.fuenteCarenciaAnterior ?? "—"} → {h.fuenteCarenciaNueva ?? "—"}
                  </p>
                  <p className="text-xs">Motivo: {h.motivo}</p>
                </li>
              ))}
            </ul>
          )}
      </div>
    </SideDrawer>
  );
}

function RegistrarAplicacion({ frascos, onCerrar }: { frascos: Frasco[]; onCerrar: () => void }) {
  const qc = useQueryClient();
  const catsQ = useQuery({ queryKey: ["sanidad", "categorias"], queryFn: fetchCategoriasHacienda });
  const estsQ = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos });
  const establecimientos = estsQ.data?.items ?? [];
  const [idFrasco, setIdFrasco] = useState<number | null>(frascos[0]?.idFrasco ?? null);
  const [fecha, setFecha] = useState(new Date().toISOString().slice(0, 10));
  const [establecimientoSel, setEstablecimientoSel] = useState<number | null>(null);
  const establecimiento = establecimientoSel ?? establecimientos[0]?.id ?? null;
  const [categoria, setCategoria] = useState<number | null>(null);
  const [dueno, setDueno] = useState<"propio" | "tercero">("propio");
  const [dosisPropia, setDosisPropia] = useState(false);
  const [cabezas, setCabezas] = useState<number | null>(null);
  const [motivoVencido, setMotivoVencido] = useState("");
  const [confirmar, setConfirmar] = useState(false);
  const [mensaje, setMensaje] = useState<string | null>(null);

  const limpiarConfirmacion = () => {
    setConfirmar(false);
    setMensaje(null);
  };

  const guardar = useMutation({
    mutationFn: () => registrarAplicacion({
      fecha,
      establecimiento: establecimiento!,
      idFrasco,
      confirmar,
      motivoVencido: motivoVencido.trim() || null,
      detalle: [{ categoria, dueno, cabezas, dosisPropia: dueno === "tercero" ? dosisPropia : false }],
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sanidad"] }); onCerrar(); },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) { setConfirmar(true); setMensaje(e.message + " Confirmá para registrarla igual."); }
      else setMensaje(e instanceof ApiError ? e.message : "No se pudo registrar la aplicación.");
    },
  });
  const falta = !idFrasco || establecimiento === null || !categoria || !cabezas || cabezas <= 0;
  return (
    <SideDrawer open title="Registrar aplicación" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        <label className="block text-sm">Frasco
          <select className={inputCls} value={idFrasco ?? ""} onChange={(e) => { setIdFrasco(Number(e.target.value)); limpiarConfirmacion(); }}>
            {frascos.map((f) => (
              <option key={f.idFrasco} value={f.idFrasco}>
                {(f.producto ?? "Producto sin nombre")} · serie {f.serie} · {formatNumero(f.dosisDisponibles, { max: 2 })} dosis · vence {formatFecha(f.vencimiento)}
              </option>))}
          </select></label>
        <label className="block text-sm">Fecha
          <input type="date" className={inputCls} value={fecha} onChange={(e) => { setFecha(e.target.value); limpiarConfirmacion(); }} required /></label>
        <SelectorEstablecimiento
          valor={establecimiento}
          establecimientos={establecimientos}
          cargando={estsQ.isLoading}
          error={estsQ.isError}
          onReintentar={() => estsQ.refetch()}
          onChange={(id) => { setEstablecimientoSel(id); limpiarConfirmacion(); }}
        />
        <label className="block text-sm">Categoría
          <select className={inputCls} value={categoria ?? ""} onChange={(e) => { setCategoria(e.target.value ? Number(e.target.value) : null); limpiarConfirmacion(); }}>
            <option value="">Elegí una categoría</option>
            {(catsQ.data?.items ?? []).map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select></label>
        <label className="block text-sm">Dueño
          <select className={inputCls} value={dueno} onChange={(e) => { setDueno(e.target.value as "propio" | "tercero"); limpiarConfirmacion(); }}>
            <option value="propio">Propia</option>
            <option value="tercero">De terceros</option>
          </select></label>
        {dueno === "tercero" && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={dosisPropia} onChange={(e) => { setDosisPropia(e.target.checked); limpiarConfirmacion(); }} />
            Usó dosis propia (genera recupero a facturar)
          </label>
        )}
        <label className="block text-sm">Cabezas
          <NumberInput value={cabezas} onChange={(v) => { setCabezas(v); limpiarConfirmacion(); }} className={inputCls} required /></label>
        <label className="block text-sm">Motivo si el frasco está vencido
          <input className={inputCls} value={motivoVencido} onChange={(e) => { setMotivoVencido(e.target.value); limpiarConfirmacion(); }}
            placeholder="Sólo si usás un frasco vencido" /></label>
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        <button type="submit" disabled={guardar.isPending || falta} className={btnPrimario}>
          {confirmar ? "Confirmar y registrar" : "Registrar"}</button>
      </form>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Frascos
function TabFrascos({ puedeCargar }: { puedeCargar: boolean }) {
  const q = useQuery({ queryKey: ["sanidad", "frascos"], queryFn: fetchFrascos });
  const [alta, setAlta] = useState(false);
  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState message="No se pudieron cargar los frascos." onRetry={() => q.refetch()} />;
  const columnas: DataTableColumn<Frasco>[] = [
    { key: "producto", header: "Producto", render: (f) => f.producto ?? "Producto sin nombre" },
    { key: "serie", header: "Serie", render: (f) => f.serie },
    { key: "senasa", header: "N° SENASA", render: (f) => f.nroSenasa ?? "—" },
    { key: "venc", header: "Vencimiento", render: (f) => formatFecha(f.vencimiento) },
    { key: "iniciales", header: "Dosis iniciales", numeric: true, render: (f) => formatNumero(f.dosisIniciales, { max: 2 }) },
    { key: "disp", header: "Disponibles", numeric: true, render: (f) => formatNumero(f.dosisDisponibles, { max: 2 }) },
  ];
  return (
    <div className="space-y-3">
      {puedeCargar && <button type="button" className={btnPrimario} onClick={() => setAlta(true)}>Nuevo frasco</button>}
      <Grilla columns={columnas} rows={q.data!.items} keyField={(f) => f.idFrasco} vacio="No hay frascos cargados." />
      {alta && <AltaFrasco onCerrar={() => setAlta(false)} />}
    </div>
  );
}

function AltaFrasco({ onCerrar }: { onCerrar: () => void }) {
  const qc = useQueryClient();
  const prodQ = useQuery({ queryKey: ["sanidad", "productos"], queryFn: fetchProductosSanitarios });
  const [idProducto, setIdProducto] = useState<number | null>(null);
  const [serie, setSerie] = useState("");
  const [nroSenasa, setNroSenasa] = useState("");
  const [vencimiento, setVencimiento] = useState("");
  const [dosisIniciales, setDosisIniciales] = useState<number | null>(null);
  const guardar = useMutation({
    mutationFn: () => crearFrasco({ idProducto, serie, nroSenasa: nroSenasa.trim() || null, vencimiento, dosisIniciales }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sanidad", "frascos"] }); onCerrar(); },
  });
  const falta = !idProducto || !serie.trim() || !vencimiento || !dosisIniciales;
  return (
    <SideDrawer open title="Nuevo frasco" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        <label className="block text-sm">Producto
          <select className={inputCls} value={idProducto ?? ""} onChange={(e) => setIdProducto(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Elegí un producto</option>
            {(prodQ.data?.items ?? []).map((p) => (
              <option key={p.idProducto} value={p.idProducto}>{nombreProducto(p)}</option>
            ))}
          </select></label>
        <label className="block text-sm">Serie
          <input className={inputCls} value={serie} onChange={(e) => setSerie(e.target.value)} required /></label>
        <label className="block text-sm">N° SENASA
          <input className={inputCls} value={nroSenasa} onChange={(e) => setNroSenasa(e.target.value)} /></label>
        <label className="block text-sm">Vencimiento
          <input type="date" className={inputCls} value={vencimiento} onChange={(e) => setVencimiento(e.target.value)} required /></label>
        <label className="block text-sm">Dosis iniciales
          <NumberInput value={dosisIniciales} onChange={setDosisIniciales} maxDecimales={2} className={inputCls} required /></label>
        {guardar.isError && <p className="text-sm text-status-danger">{guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar."}</p>}
        <button type="submit" disabled={guardar.isPending || falta} className={btnPrimario}>Guardar</button>
      </form>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Productos
function TabProductos({ esAdmin }: { esAdmin: boolean }) {
  const q = useQuery({ queryKey: ["sanidad", "productos"], queryFn: fetchProductosSanitarios });
  const [editando, setEditando] = useState<ProductoSanitario | null>(null);
  const [agregando, setAgregando] = useState(false);

  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState message="No se pudieron cargar los productos." onRetry={() => q.refetch()} />;

  const tipos = q.data?.tipos?.length ? q.data.tipos : [...TIPOS_PRODUCTO_DEFAULT];
  const columnas: DataTableColumn<ProductoSanitario>[] = [
    {
      key: "nombre",
      header: "Producto",
      render: (p) => {
        const esPendiente = p.estadoDefinicion === "a_confirmar" || Boolean(p.sinCarencia);
        const rubrosTexto = (p.rubros ?? []).map((r) => r.rubro).join(", ");
        return (
          <div className="space-y-0.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-medium">{nombreProducto(p)}</span>
              {esPendiente && (
                <span className="rounded-full border border-status-warning bg-status-warning-bg px-1.5 py-0.5 text-[11px] font-medium">
                  A confirmar
                </span>
              )}
            </div>
            {(rubrosTexto || p.estadoDefinicion === "a_confirmar") && (
              <p className="text-xs text-ink-secondary">
                Rubro Compras: {rubrosTexto || "A confirmar"}
              </p>
            )}
            {p.notaClinica && (
              <p className="text-xs text-ink-secondary break-words">{p.notaClinica}</p>
            )}
          </div>
        );
      },
    },
    { key: "tipo", header: "Tipo", render: (p) => p.tipo },
    { key: "dosis", header: "Dosis por cabeza", numeric: true, render: (p) => `${formatNumero(p.dosisPorCabeza, { max: 3 })} ${p.unidadDosis}` },
    { key: "carencia", header: "Carencia (días)", numeric: true, render: (p) => (p.carenciaDias == null ? <span className="text-status-danger">Falta</span> : formatNumero(p.carenciaDias)) },
    { key: "fuente", header: "Fuente de carencia", render: (p) => p.fuenteCarencia ?? "—" },
    ...(esAdmin ? [{
      key: "acciones",
      header: "",
      align: "right" as const,
      render: (p: ProductoSanitario) => (
        <button type="button" className="text-sm text-finance hover:underline" onClick={() => setEditando(p)}>
          Editar
        </button>
      ),
    }] : []),
  ];

  return (
    <div className="space-y-3">
      {esAdmin && (
        <button type="button" className={btnPrimario} onClick={() => setAgregando(true)}>
          Agregar producto
        </button>
      )}
      <Grilla columns={columnas} rows={q.data!.items} keyField={(p) => p.idProducto} vacio="No hay productos sanitarios cargados." />
      {editando && (
        <EditorProductoSanitario producto={editando} tipos={tipos} onCerrar={() => setEditando(null)} />
      )}
      {agregando && (
        <EditorProductoSanitario producto={null} tipos={tipos} onCerrar={() => setAgregando(false)} />
      )}
    </div>
  );
}

function EditorProductoSanitario({
  producto,
  tipos,
  onCerrar,
}: {
  producto: ProductoSanitario | null;
  tipos: string[];
  onCerrar: () => void;
}) {
  const qc = useQueryClient();
  const [busqueda, setBusqueda] = useState("");
  const catalogoQ = useQuery({
    queryKey: ["sanidad", "catalogo-productos", busqueda.trim()],
    queryFn: () => buscarProductosCatalogo(busqueda.trim()),
    enabled: producto === null && busqueda.trim().length >= 2,
  });
  const [idProductoSel, setIdProductoSel] = useState<number | null>(producto?.idProducto ?? null);
  const [tipo, setTipo] = useState(producto?.tipo ?? tipos[0] ?? "vacuna");
  const [dosisPorCabeza, setDosisPorCabeza] = useState<number | null>(producto?.dosisPorCabeza ?? null);
  const [unidadDosis, setUnidadDosis] = useState(producto?.unidadDosis ?? "");
  const [carenciaDias, setCarenciaDias] = useState<number | null>(producto?.carenciaDias ?? null);
  const [fuenteCarencia, setFuenteCarencia] = useState(producto?.fuenteCarencia ?? "");

  const idProducto = producto?.idProducto ?? idProductoSel;
  const carenciaNegativa = carenciaDias !== null && carenciaDias < 0;
  const faltaFuenteCarencia = carenciaDias !== null && !carenciaNegativa && !fuenteCarencia.trim();

  const guardar = useMutation({
    mutationFn: () => guardarProductoSanitario(idProducto!, {
      tipo,
      dosisPorCabeza: dosisPorCabeza!,
      unidadDosis: unidadDosis.trim(),
      carenciaDias,
      fuenteCarencia: fuenteCarencia.trim() || null,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      onCerrar();
    },
  });

  const falta = !idProducto || !tipo || !dosisPorCabeza || dosisPorCabeza <= 0 || !unidadDosis.trim()
    || carenciaNegativa || faltaFuenteCarencia;

  return (
    <SideDrawer
      open
      title={producto ? "Editar producto sanitario" : "Agregar producto sanitario"}
      subtitulo={producto ? nombreProducto(producto) : undefined}
      onClose={onCerrar}
    >
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        {producto === null && (
          <>
            <label className="block text-sm">Buscar producto en el catálogo
              <input
                className={inputCls}
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
                placeholder="Escribí al menos 2 letras del nombre…"
              />
            </label>
            <label className="block text-sm">Producto
              <select
                className={inputCls}
                value={idProductoSel ?? ""}
                onChange={(e) => setIdProductoSel(e.target.value ? Number(e.target.value) : null)}
                disabled={catalogoQ.isLoading || (catalogoQ.data?.length ?? 0) === 0}
              >
                <option value="">
                  {catalogoQ.isLoading
                    ? "Buscando productos…"
                    : busqueda.trim().length < 2
                      ? "Buscá un producto para elegirlo"
                      : (catalogoQ.data?.length ?? 0) === 0
                        ? "Sin coincidencias"
                        : "Elegí un producto"}
                </option>
                {(catalogoQ.data ?? []).map((item) => (
                  <option key={item.idProducto} value={item.idProducto}>{item.producto}</option>
                ))}
              </select>
            </label>
          </>
        )}
        <label className="block text-sm">Tipo
          <select className={inputCls} value={tipo} onChange={(e) => setTipo(e.target.value)}>
            {tipos.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className="block text-sm">Dosis por cabeza
          <NumberInput value={dosisPorCabeza} onChange={setDosisPorCabeza} maxDecimales={3} className={inputCls} required />
        </label>
        <label className="block text-sm">Unidad de dosis
          <input className={inputCls} value={unidadDosis} onChange={(e) => setUnidadDosis(e.target.value)}
            placeholder="ml, cc, dosis…" required />
        </label>
        <label className="block text-sm">Carencia (días)
          <NumberInput
            value={carenciaDias}
            onChange={(v) => setCarenciaDias(v === null ? null : Math.trunc(v))}
            maxDecimales={0}
            className={inputCls}
            placeholder="Sin cargar"
          />
        </label>
        <label className="block text-sm">Fuente de carencia
          <input className={inputCls} value={fuenteCarencia} onChange={(e) => setFuenteCarencia(e.target.value)}
            placeholder="Prospecto o marbete" />
        </label>
        {carenciaNegativa && (
          <p className="text-xs text-status-danger">La carencia (período de retiro) no puede ser negativa.</p>
        )}
        {faltaFuenteCarencia && (
          <p className="text-xs text-status-danger">
            Indicá la fuente de la carencia (prospecto o marbete) cuando cargás los días de retiro.
          </p>
        )}
        {guardar.isError && (
          <p className="text-sm text-status-danger">
            {guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar el producto."}
          </p>
        )}
        <button type="submit" disabled={guardar.isPending || falta} className={btnPrimario}>Guardar</button>
      </form>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Trabajos veterinarios
function TabTrabajos({ puedeCargar }: { puedeCargar: boolean }) {
  const q = useQuery({ queryKey: ["sanidad", "trabajos"], queryFn: fetchTrabajos });
  const [alta, setAlta] = useState(false);
  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState message="No se pudieron cargar los trabajos." onRetry={() => q.refetch()} />;
  const columnas: DataTableColumn<TrabajoVeterinario>[] = [
    { key: "fecha", header: "Fecha", render: (t) => formatFecha(t.fecha) },
    { key: "tipo", header: "Trabajo", render: (t) => t.tipo },
    { key: "categoria", header: "Categoría", render: (t) => t.categoria ?? "—" },
    { key: "cabezas", header: "Cabezas", numeric: true, render: (t) => formatNumero(t.cabezas) },
    { key: "pos", header: "Positivos", numeric: true, render: (t) => (t.resultadoPositivo == null ? "—" : formatNumero(t.resultadoPositivo)) },
    { key: "neg", header: "Negativos", numeric: true, render: (t) => (t.resultadoNegativo == null ? "—" : formatNumero(t.resultadoNegativo)) },
    { key: "factura", header: "Factura", render: (t) => t.numeroFactura ?? "—" },
  ];
  return (
    <div className="space-y-3">
      {puedeCargar && <button type="button" className={btnPrimario} onClick={() => setAlta(true)}>Nuevo trabajo</button>}
      <Grilla columns={columnas} rows={q.data!.items} keyField={(t) => t.idTrabajo} vacio="No hay trabajos registrados." />
      {alta && <AltaTrabajo tipos={q.data!.tipos} onCerrar={() => setAlta(false)} />}
    </div>
  );
}

function AltaTrabajo({ tipos, onCerrar }: { tipos: string[]; onCerrar: () => void }) {
  const qc = useQueryClient();
  const catsQ = useQuery({ queryKey: ["sanidad", "categorias"], queryFn: fetchCategoriasHacienda });
  const facturasQ = useQuery({ queryKey: ["sanidad", "facturas-veterinario"], queryFn: fetchFacturasVeterinario });
  const [fecha, setFecha] = useState(new Date().toISOString().slice(0, 10));
  const [tipo, setTipo] = useState(tipos[0] ?? "Tacto");
  const [categoria, setCategoria] = useState<number | null>(null);
  const [cabezas, setCabezas] = useState<number | null>(null);
  const [pos, setPos] = useState<number | null>(null);
  const [neg, setNeg] = useState<number | null>(null);
  const [idCompra, setIdCompra] = useState<number | null>(null);
  const guardar = useMutation({
    mutationFn: () => crearTrabajo({ fecha, tipo, categoria, cabezas, resultadoPositivo: pos, resultadoNegativo: neg, idCompra }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sanidad", "trabajos"] }); qc.invalidateQueries({ queryKey: ["sanidad", "facturas-veterinario"] }); onCerrar(); },
  });
  const facturas = facturasQ.data?.items ?? [];
  const falta = !tipo || !cabezas;
  return (
    <SideDrawer open title="Nuevo trabajo veterinario" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        <label className="block text-sm">Fecha
          <input type="date" className={inputCls} value={fecha} onChange={(e) => setFecha(e.target.value)} required /></label>
        <label className="block text-sm">Tipo de trabajo
          <select className={inputCls} value={tipo} onChange={(e) => setTipo(e.target.value)}>
            {tipos.map((t) => <option key={t} value={t}>{t}</option>)}
          </select></label>
        <label className="block text-sm">Categoría
          <select className={inputCls} value={categoria ?? ""} onChange={(e) => setCategoria(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Sin categoría</option>
            {(catsQ.data?.items ?? []).map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select></label>
        <label className="block text-sm">Cabezas
          <NumberInput value={cabezas} onChange={setCabezas} className={inputCls} required /></label>
        <div className="grid grid-cols-2 gap-2">
          <label className="block text-sm">Positivos
            <NumberInput value={pos} onChange={setPos} className={inputCls} /></label>
          <label className="block text-sm">Negativos
            <NumberInput value={neg} onChange={setNeg} className={inputCls} /></label>
        </div>
        <fieldset className="text-sm">
          <legend className="mb-1">Factura del veterinario (opcional)</legend>
          <div className="max-h-40 space-y-1 overflow-auto rounded-md border border-border p-2">
            <label className="flex items-center gap-2">
              <input type="radio" name="factura" checked={idCompra === null} onChange={() => setIdCompra(null)} />
              <span>Sin factura</span>
            </label>
            {facturas.map((f: FacturaVeterinario) => (
              <label key={f.idCompra} className="flex items-center gap-2">
                <input type="radio" name="factura" checked={idCompra === f.idCompra} onChange={() => setIdCompra(f.idCompra)} />
                <span>{f.tipoDocumento ?? ""} {f.numeroDocumento ?? ""} · {formatFecha(f.fecha)}{f.importe != null ? ` · ${formatMoneda(f.importe)}` : ""}</span>
              </label>
            ))}
            {facturas.length === 0 && <p className="text-ink-secondary">No hay facturas del veterinario sin vincular.</p>}
          </div>
        </fieldset>
        {guardar.isError && <p className="text-sm text-status-danger">{guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar."}</p>}
        <button type="submit" disabled={guardar.isPending || falta} className={btnPrimario}>Guardar</button>
      </form>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Observados
function TabObservados({ puedeCargar }: { puedeCargar: boolean }) {
  const q = useQuery({ queryKey: ["sanidad", "observados"], queryFn: fetchObservados });
  const [alta, setAlta] = useState(false);
  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState message="No se pudieron cargar los observados." onRetry={() => q.refetch()} />;
  const columnas: DataTableColumn<Observado>[] = [
    { key: "fecha", header: "Fecha", render: (o) => formatFecha(o.fecha) },
    { key: "caravana", header: "Caravana", render: (o) => o.caravana },
    { key: "cuig", header: "CUIG", render: (o) => o.cuig ?? "—" },
    { key: "motivo", header: "Motivo", render: (o) => o.motivo },
    { key: "resultado", header: "Resultado", render: (o) => o.resultado ?? "—" },
    { key: "destino", header: "Destino", render: (o) => o.destino ?? "—" },
  ];
  return (
    <div className="space-y-3">
      {puedeCargar && <button type="button" className={btnPrimario} onClick={() => setAlta(true)}>Nuevo observado</button>}
      <Grilla columns={columnas} rows={q.data!.items} keyField={(o) => o.idObservado} vacio="No hay animales observados." />
      {alta && <AltaObservado onCerrar={() => setAlta(false)} />}
    </div>
  );
}

function AltaObservado({ onCerrar }: { onCerrar: () => void }) {
  const qc = useQueryClient();
  const [fecha, setFecha] = useState(new Date().toISOString().slice(0, 10));
  const [caravana, setCaravana] = useState("");
  const [cuig, setCuig] = useState("");
  const [motivo, setMotivo] = useState("");
  const [resultado, setResultado] = useState("");
  const [destino, setDestino] = useState("");
  const guardar = useMutation({
    mutationFn: () => crearObservado({ fecha, caravana, cuig: cuig.trim() || null, motivo,
      resultado: resultado.trim() || null, destino: destino.trim() || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["sanidad", "observados"] }); onCerrar(); },
  });
  const falta = !caravana.trim() || !motivo.trim();
  return (
    <SideDrawer open title="Nuevo observado" onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        <label className="block text-sm">Fecha
          <input type="date" className={inputCls} value={fecha} onChange={(e) => setFecha(e.target.value)} required /></label>
        <label className="block text-sm">Caravana
          <input className={inputCls} value={caravana} onChange={(e) => setCaravana(e.target.value)} required /></label>
        <label className="block text-sm">CUIG
          <input className={inputCls} value={cuig} onChange={(e) => setCuig(e.target.value)} /></label>
        <label className="block text-sm">Motivo
          <input className={inputCls} value={motivo} onChange={(e) => setMotivo(e.target.value)} required /></label>
        <label className="block text-sm">Resultado
          <input className={inputCls} value={resultado} onChange={(e) => setResultado(e.target.value)} /></label>
        <label className="block text-sm">Destino
          <input className={inputCls} value={destino} onChange={(e) => setDestino(e.target.value)} /></label>
        {guardar.isError && <p className="text-sm text-status-danger">{guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar."}</p>}
        <button type="submit" disabled={guardar.isPending || falta} className={btnPrimario}>Guardar</button>
      </form>
    </SideDrawer>
  );
}

// -------------------------------------------------------------------- Actas de vacunación
function TabActas({ esAdmin, ejercicio }: { esAdmin: boolean; ejercicio: number }) {
  const q = useQuery({ queryKey: ["sanidad", "actas"], queryFn: fetchActas, enabled: esAdmin });
  const estsQ = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos, enabled: esAdmin });
  const [importando, setImportando] = useState(false);

  if (!esAdmin) {
    return <p className="text-sm text-ink-secondary">Las actas de vacunación se consultan y cargan con usuario Administrador.</p>;
  }
  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState message="No se pudieron cargar las actas." onRetry={() => q.refetch()} />;
  const nombreEst = new Map((estsQ.data?.items ?? []).map((e) => [e.id, e.nombre]));
  const contraste = q.data!.contraste;
  const columnas: DataTableColumn<ActaVacunacion>[] = [
    { key: "fecha", header: "Fecha", render: (a) => formatFecha(a.fecha) },
    { key: "establecimiento", header: "Establecimiento", render: (a) => nombreEst.get(a.idEstablecimiento) ?? "—" },
    { key: "tipo", header: "Archivo", render: (a) => (a.tipoArchivo ?? "xlsx").toUpperCase() },
    { key: "renglones", header: "Categorías", numeric: true, render: (a) => formatNumero(a.renglones) },
    { key: "cabezas", header: "Cabezas", numeric: true, render: (a) => formatNumero(a.cabezas) },
    { key: "archivo", header: "", render: (a) => (
      <a className="text-sm text-finance hover:underline" href={`${API_BASE_URL}${urlArchivoActa(a.idActa)}`}
        target="_blank" rel="noreferrer">Ver original</a>) },
  ];
  return (
    <div className="space-y-3">
      <button type="button" className={btnPrimario} onClick={() => setImportando(true)}>Cargar acta</button>
      <Grilla columns={columnas} rows={q.data!.items} keyField={(a) => a.idActa} vacio="No hay actas registradas." />
      {contraste.length > 0 && (
        <div className="rounded-md border border-status-warning bg-status-warning-bg p-3 text-sm">
          <p className="font-medium">Diferencias contra la existencia teórica:</p>
          {contraste.map((c) => (
            <div key={c.idActa} className="mt-1">
              <span className="text-ink-secondary">Acta del {formatFecha(c.fecha)}: </span>
              {c.diferencias.map((d) => (
                <span key={d.idCategoria} className="mr-3">{d.categoria ?? ""} {d.cabezasActa} vs {d.cabezasTeorica} ({d.diferencia > 0 ? "+" : ""}{d.diferencia})</span>
              ))}
            </div>
          ))}
        </div>
      )}
      {importando && <ImportarActa ejercicio={ejercicio} onCerrar={() => setImportando(false)} />}
    </div>
  );
}

type RenglonActa = { categoria: string; cabezas: number };
type CargaActa = {
  modo: "excel" | "manual";
  archivo: File;
  fecha: string;
  establecimiento: number;
  renglones: RenglonActa[];
};
type SolicitudPreviewActa = { id: number; version: number; carga: CargaActa };
type VistaPreviaActa = { version: number; carga: CargaActa; resultado: PreviewActa };

function ImportarActa({ ejercicio, onCerrar }: { ejercicio: number; onCerrar: () => void }) {
  const qc = useQueryClient();
  const estsQ = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos });
  const catsQ = useQuery({ queryKey: ["sanidad", "categorias"], queryFn: fetchCategoriasHacienda });
  const establecimientos = estsQ.data?.items ?? [];
  const [modo, setModo] = useState<"excel" | "manual">("excel");
  const [archivo, setArchivo] = useState<File | null>(null);
  const [fecha, setFecha] = useState(`${ejercicio + 1}-10-01`);
  const [establecimientoSel, setEstablecimientoSel] = useState<number | null>(null);
  const establecimiento = establecimientoSel ?? establecimientos[0]?.id ?? null;
  const [renglones, setRenglones] = useState<RenglonActa[]>([{ categoria: "", cabezas: 0 }]);
  const [vistaPrevia, setVistaPrevia] = useState<VistaPreviaActa | null>(null);
  const [versionDatos, setVersionDatos] = useState(0);
  const [previewEnCurso, setPreviewEnCurso] = useState(false);
  const [mensaje, setMensaje] = useState<string | null>(null);

  const versionDatosRef = useRef(0);
  const secuenciaPreviewRef = useRef(0);
  const solicitudPreviewActivaRef = useRef<number | null>(null);

  const invalidarPreview = () => {
    const siguiente = versionDatosRef.current + 1;
    versionDatosRef.current = siguiente;
    solicitudPreviewActivaRef.current = null;
    setVersionDatos(siguiente);
    setPreviewEnCurso(false);
    setVistaPrevia(null);
    setMensaje(null);
  };

  const limpios = () => renglones.filter((r) => r.categoria.trim() && r.cabezas > 0);
  const previsualizarMut = useMutation({
    mutationFn: ({ carga }: SolicitudPreviewActa) => (carga.modo === "excel"
      ? importarActaExcel(carga.archivo, carga.fecha, carga.establecimiento, true)
      : importarActaManual(carga.archivo, carga.fecha, carga.establecimiento, carga.renglones, true)),
    onSuccess: (resultado, solicitud) => {
      if (solicitudPreviewActivaRef.current !== solicitud.id || versionDatosRef.current !== solicitud.version) return;
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setMensaje(null);
      setVistaPrevia({ version: solicitud.version, carga: solicitud.carga, resultado });
    },
    onError: (e, solicitud) => {
      if (solicitudPreviewActivaRef.current !== solicitud.id || versionDatosRef.current !== solicitud.version) return;
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setVistaPrevia(null);
      setMensaje(e instanceof ApiError ? e.message : "No se pudo procesar el acta.");
    },
  });
  const confirmarMut = useMutation({
    mutationFn: (carga: CargaActa) => (carga.modo === "excel"
      ? importarActaExcel(carga.archivo, carga.fecha, carga.establecimiento, false)
      : importarActaManual(carga.archivo, carga.fecha, carga.establecimiento, carga.renglones, false)),
    onSuccess: () => {
      setMensaje(null);
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      onCerrar();
    },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudo procesar el acta."),
  });

  const faltaManual = modo === "manual" && limpios().length === 0;
  const vistaPreviaVigente = vistaPrevia !== null && vistaPrevia.version === versionDatos;
  const preview = vistaPreviaVigente ? vistaPrevia.resultado : null;
  const puedePrevisualizar = Boolean(archivo) && establecimiento !== null && !faltaManual && !previewEnCurso && !confirmarMut.isPending;
  const puedeConfirmar = vistaPreviaVigente && Boolean(archivo) && establecimiento !== null && !faltaManual && !previewEnCurso && !confirmarMut.isPending;

  const lanzarPreview = () => {
    if (!archivo || establecimiento === null || faltaManual || previewEnCurso || confirmarMut.isPending) return;
    const id = ++secuenciaPreviewRef.current;
    const version = versionDatosRef.current;
    const carga: CargaActa = {
      modo,
      archivo,
      fecha,
      establecimiento,
      renglones: modo === "manual" ? limpios().map((r) => ({ categoria: r.categoria, cabezas: r.cabezas })) : [],
    };
    solicitudPreviewActivaRef.current = id;
    setPreviewEnCurso(true);
    setVistaPrevia(null);
    setMensaje(null);
    previsualizarMut.mutate({ id, version, carga });
  };

  const lanzarConfirmar = () => {
    if (!vistaPrevia || vistaPrevia.version !== versionDatosRef.current || previewEnCurso || confirmarMut.isPending) return;
    setMensaje(null);
    confirmarMut.mutate(vistaPrevia.carga);
  };

  return (
    <SideDrawer open title="Cargar acta de vacunación" onClose={onCerrar}>
      <div className="space-y-3">
        <Segmentos size="sm" etiqueta="Formato del acta" valor={modo}
          opciones={[{ id: "excel", label: "Excel" }, { id: "manual", label: "PDF / foto escaneada" }]}
          onChange={(m) => { if (m !== modo) { setModo(m); invalidarPreview(); } }} />
        <p className="text-sm text-ink-secondary">
          {modo === "excel"
            ? "Subí el Excel con las columnas Categoría y Cabezas."
            : "Subí el PDF o la foto del acta (se conserva como respaldo) y cargá a mano las categorías y cabezas que leíste."}
        </p>
        <label className="block text-sm">Archivo
          <input type="file" className={inputCls} accept={modo === "excel" ? ".xlsx" : ".pdf,.jpg,.jpeg"}
            onChange={(e) => { setArchivo(e.target.files?.[0] ?? null); invalidarPreview(); }} /></label>
        <div className="grid grid-cols-2 gap-2">
          <label className="block text-sm">Fecha
            <input type="date" className={inputCls} value={fecha} onChange={(e) => {
              if (e.target.value !== fecha) {
                setFecha(e.target.value);
                invalidarPreview();
              }
            }} /></label>
          <SelectorEstablecimiento
            valor={establecimiento}
            establecimientos={establecimientos}
            cargando={estsQ.isLoading}
            error={estsQ.isError}
            onReintentar={() => estsQ.refetch()}
            onChange={(siguiente) => {
              if (siguiente !== establecimiento) {
                setEstablecimientoSel(siguiente);
                invalidarPreview();
              }
            }}
          />
        </div>
        {modo === "manual" && (
          <div className="space-y-2">
            <p className="text-sm font-medium">Renglones leídos del acta</p>
            <datalist id="sanidad-categorias-acta">
              {(catsQ.data?.items ?? []).map((c) => <option key={c.id} value={c.nombre} />)}
            </datalist>
            {renglones.map((r, i) => (
              <div key={i} className="flex gap-2" onInput={invalidarPreview} onPaste={invalidarPreview}>
                <input className={inputCls} list="sanidad-categorias-acta" placeholder="Categoría" value={r.categoria}
                  onChange={(e) => {
                    const valor = e.target.value;
                    setRenglones((rs) => rs.map((x, j) => (j === i ? { ...x, categoria: valor } : x)));
                    invalidarPreview();
                  }} />
                <NumberInput value={r.cabezas || null} onChange={(v) => {
                  const valor = v ?? 0;
                  if (valor !== r.cabezas) {
                    setRenglones((rs) => rs.map((x, j) => (j === i ? { ...x, cabezas: valor } : x)));
                    invalidarPreview();
                  }
                }}
                  className={inputCls} />
                <button type="button" className="text-sm text-status-danger" onClick={() => {
                  setRenglones((rs) => rs.filter((_, j) => j !== i));
                  invalidarPreview();
                }}>×</button>
              </div>
            ))}
            <button type="button" className="text-sm text-finance hover:underline"
              onClick={() => {
                setRenglones((rs) => [...rs, { categoria: "", cabezas: 0 }]);
                invalidarPreview();
              }}>Agregar renglón</button>
          </div>
        )}
        {mensaje && <p className="text-sm text-status-danger">{mensaje}</p>}
        {preview && (
          <div className="rounded-md border border-border p-2 text-sm">
            <p>Nuevas: {preview.conteos.nuevos} · existentes: {preview.conteos.existentes} · incompletas: {preview.conteos.incompletos}</p>
            <ul className="mt-1 list-disc pl-5">
              {preview.filas.map((f) => (
                <li key={f.fila} className={f.estado === "incompleta" ? "text-status-danger" : ""}>
                  {f.categoria ?? "—"} {f.cabezas ?? ""} · {f.estado} ({f.fundamento})
                </li>))}
            </ul>
          </div>
        )}
        <div className="flex gap-2">
          <button type="button" className={btnSecundario}
            disabled={!puedePrevisualizar} onClick={lanzarPreview}>Previsualizar</button>
          <button type="button" className={btnPrimario}
            disabled={!puedeConfirmar} onClick={lanzarConfirmar}>Confirmar</button>
        </div>
      </div>
    </SideDrawer>
  );
}
