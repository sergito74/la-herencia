"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { NumberInput } from "@/components/ui/NumberInput";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  aplicarRecuentoCarga,
  fetchExistencias,
  previsualizarRecuentoCarga,
  type Existencia,
  type PreviaRecuento,
  type RecuentoCargaRenglonInput,
  type RecuentoCargaResultado,
} from "@/services/remitosApi";

function hoyIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

const PREFIJOS_AGROQUIMICO = [
  "agroqu",
  "herbicid",
  "insecticid",
  "fungicid",
  "coadyuv",
  "curasem",
  "fitosanit",
  "acaricid",
  "desecant",
];

function esAgroquimico(tipo: string | null): boolean {
  const t = (tipo ?? "").trim().toLowerCase();
  return t !== "" && PREFIJOS_AGROQUIMICO.some((p) => t.includes(p));
}

function prioridadTipo(tipo: string | null): number {
  const t = (tipo ?? "").trim().toLowerCase();
  if (esAgroquimico(tipo)) return 0;
  if (t.includes("fertiliz")) return 1;
  if (t.includes("semill")) return 2;
  if (t) return 3;
  return 4;
}

// 22/12/2026: borrador del recuento en el teléfono. Lo cargado se guarda solo mientras se cuenta, así no se pierde si
// se cierra o recarga la página, ni si la sesión se cierra por inactividad (30 min). Se borra al confirmar o al
// descartarlo. Uno por usuario.
const BORRADOR_VERSION = 1;

interface BorradorRecuento {
  v: number;
  fecha: string;
  cantidades: Record<number, number | null>;
  motivo: string;
  guardado: number;
}

const claveBorrador = (idUsuario: number) => `la-herencia:recuento-insumos:borrador:${idUsuario}`;

function leerBorrador(idUsuario: number): BorradorRecuento | null {
  try {
    const b = JSON.parse(localStorage.getItem(claveBorrador(idUsuario)) ?? "null") as BorradorRecuento | null;
    if (!b || b.v !== BORRADOR_VERSION || typeof b.cantidades !== "object") return null;
    return Object.values(b.cantidades).some((c) => c != null) ? b : null;
  } catch {
    return null;
  }
}

function borrarBorrador(idUsuario: number) {
  try {
    localStorage.removeItem(claveBorrador(idUsuario));
  } catch {
    /* sin almacenamiento */
  }
}

function horaBorrador(ms: number): string {
  const d = new Date(ms);
  const dos = (n: number) => String(n).padStart(2, "0");
  return `${dos(d.getDate())}/${dos(d.getMonth() + 1)} ${dos(d.getHours())}:${dos(d.getMinutes())}`;
}

const FILTRO_AGRO = "__AGROQUIMICOS__";
const FILTRO_CONTADOS = "__SOLO_CONTADOS__";

interface CargaRecuentoInsumos {
  fecha: string;
  renglones: RecuentoCargaRenglonInput[];
}

interface SolicitudPreviaInsumos {
  id: number;
  version: number;
  carga: CargaRecuentoInsumos;
}

interface VistaPreviaInsumos {
  version: number;
  carga: CargaRecuentoInsumos;
  resultado: PreviaRecuento;
}

/** 052 FR-017 / T092 (TEC-029): recuento de agroquímicos e insumos desde el celular (una columna, sin scroll horizontal).
 * Usa el mismo patrón de versión + snapshot de T074 (actas): toda edición invalida la vista previa en curso o vigente,
 * las respuestas tardías se descartan y la confirmación envía exactamente la carga revisada. */
export default function RecuentoInsumosMovilPage() {
  const { usuario } = useAuth();
  const soloLectura = usuario?.rol === "Lectura";
  const esCampo = usuario?.rol === "Campo";
  const qc = useQueryClient();

  const [fecha, setFecha] = useState(hoyIso);
  const [busqueda, setBusqueda] = useState("");
  const [tipoFiltro, setTipoFiltro] = useState<string>("");
  const [incluirSinStock, setIncluirSinStock] = useState(false);
  const [cantidades, setCantidades] = useState<Record<number, number | null>>({});
  const [motivo, setMotivo] = useState("");
  const [vistaPrevia, setVistaPrevia] = useState<VistaPreviaInsumos | null>(null);
  const [versionDatos, setVersionDatos] = useState(0);
  const [previewEnCurso, setPreviewEnCurso] = useState(false);
  const [resultado, setResultado] = useState<RecuentoCargaResultado | null>(null);
  const [errorMensaje, setErrorMensaje] = useState<string | null>(null);

  const [recuperado, setRecuperado] = useState<{ productos: number; guardado: number } | null>(null);
  const borradorListoRef = useRef(false);
  const idUsuario = usuario?.idUsuario ?? null;

  // Recupera el borrador una sola vez, cuando se sabe quién es el usuario.
  useEffect(() => {
    if (idUsuario == null || borradorListoRef.current) return;
    borradorListoRef.current = true;
    const b = leerBorrador(idUsuario);
    if (!b) return;
    setFecha(b.fecha || hoyIso());
    setCantidades(b.cantidades);
    setMotivo(b.motivo ?? "");
    setRecuperado({ productos: Object.values(b.cantidades).filter((c) => c != null).length, guardado: b.guardado });
  }, [idUsuario]);

  // Guarda en el teléfono cada cambio; sin cantidades no queda borrador.
  useEffect(() => {
    if (idUsuario == null || !borradorListoRef.current) return;
    const hay = Object.values(cantidades).some((c) => c != null);
    if (!hay) {
      borrarBorrador(idUsuario);
      return;
    }
    try {
      const b: BorradorRecuento = { v: BORRADOR_VERSION, fecha, cantidades, motivo, guardado: Date.now() };
      localStorage.setItem(claveBorrador(idUsuario), JSON.stringify(b));
    } catch {
      /* sin almacenamiento: se sigue sin borrador */
    }
  }, [idUsuario, fecha, cantidades, motivo]);

  const hayCargaSinConfirmar = Object.values(cantidades).some((c) => c != null);

  // Aviso del navegador al cerrar o recargar con un recuento sin confirmar.
  useEffect(() => {
    if (!hayCargaSinConfirmar) return;
    const avisar = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", avisar);
    return () => window.removeEventListener("beforeunload", avisar);
  }, [hayCargaSinConfirmar]);

  const versionDatosRef = useRef(0);
  const secuenciaPreviewRef = useRef(0);
  const solicitudPreviewActivaRef = useRef<number | null>(null);

  const existenciasQ = useQuery({
    queryKey: ["stock", "existencias", "recuento-movil", incluirSinStock ? "todos" : "conStock"],
    queryFn: () => fetchExistencias({ estado: incluirSinStock ? "todos" : "conStock" }),
    staleTime: 0,
  });

  const productosOrdenados = useMemo<Existencia[]>(() => {
    const items = existenciasQ.data?.items ?? [];
    return [...items].sort((a, b) => {
      const pa = prioridadTipo(a.tipo);
      const pb = prioridadTipo(b.tipo);
      if (pa !== pb) return pa - pb;
      return a.producto.localeCompare(b.producto, "es");
    });
  }, [existenciasQ.data]);

  const tiposDisponibles = useMemo(() => {
    const set = new Set<string>();
    for (const p of productosOrdenados) {
      if (p.tipo) set.add(p.tipo);
    }
    return [...set].sort((a, b) => {
      const pa = prioridadTipo(a);
      const pb = prioridadTipo(b);
      if (pa !== pb) return pa - pb;
      return a.localeCompare(b, "es");
    });
  }, [productosOrdenados]);

  const hayAgroquimicos = useMemo(
    () => productosOrdenados.some((p) => esAgroquimico(p.tipo)),
    [productosOrdenados],
  );

  const productosFiltrados = useMemo(() => {
    const q = busqueda.trim().toLowerCase();
    return productosOrdenados.filter((p) => {
      if (tipoFiltro === FILTRO_CONTADOS) {
        if (cantidades[p.idProducto] == null) return false;
      } else if (tipoFiltro === FILTRO_AGRO) {
        if (!esAgroquimico(p.tipo)) return false;
      } else if (tipoFiltro) {
        if (p.tipo !== tipoFiltro) return false;
      }
      if (!q) return true;
      return (
        p.producto.toLowerCase().includes(q) ||
        (p.ingredienteActivo ?? "").toLowerCase().includes(q) ||
        (p.tipo ?? "").toLowerCase().includes(q)
      );
    });
  }, [productosOrdenados, tipoFiltro, busqueda, cantidades]);

  const mapaProductos = useMemo(() => {
    const m = new Map<number, Existencia>();
    for (const p of productosOrdenados) m.set(p.idProducto, p);
    return m;
  }, [productosOrdenados]);

  const renglonesContados = useMemo<RecuentoCargaRenglonInput[]>(() => {
    const out: RecuentoCargaRenglonInput[] = [];
    for (const [idStr, cant] of Object.entries(cantidades)) {
      if (cant == null) continue;
      const idProducto = Number(idStr);
      const info = mapaProductos.get(idProducto);
      out.push({
        idProducto,
        cantidad: cant,
        unidad: info?.unidadBase ?? null,
      });
    }
    return out;
  }, [cantidades, mapaProductos]);

  const invalidarPrevia = () => {
    const siguiente = versionDatosRef.current + 1;
    versionDatosRef.current = siguiente;
    solicitudPreviewActivaRef.current = null;
    setVersionDatos(siguiente);
    setPreviewEnCurso(false);
    setVistaPrevia(null);
    setErrorMensaje(null);
    setResultado(null);
  };

  const previsualizarMut = useMutation({
    mutationFn: ({ carga }: SolicitudPreviaInsumos) =>
      previsualizarRecuentoCarga({
        fecha: carga.fecha,
        motivo: null,
        renglones: carga.renglones,
      }),
    onSuccess: (res, solicitud) => {
      if (solicitudPreviewActivaRef.current !== solicitud.id || versionDatosRef.current !== solicitud.version) return;
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setErrorMensaje(null);
      setVistaPrevia({ version: solicitud.version, carga: solicitud.carga, resultado: res });
    },
    onError: (e, solicitud) => {
      if (solicitudPreviewActivaRef.current !== solicitud.id || versionDatosRef.current !== solicitud.version) return;
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setVistaPrevia(null);
      setErrorMensaje(e instanceof ApiError ? e.message : "No se pudo calcular la vista previa del recuento.");
    },
  });

  const confirmarMut = useMutation({
    mutationFn: ({ carga, motivoConfirmado }: { carga: CargaRecuentoInsumos; motivoConfirmado: string }) =>
      aplicarRecuentoCarga({
        fecha: carga.fecha,
        motivo: motivoConfirmado,
        renglones: carga.renglones,
      }),
    onSuccess: (res) => {
      if (idUsuario != null) borrarBorrador(idUsuario);
      setCantidades({});
      setRecuperado(null);
      qc.invalidateQueries({ queryKey: ["existencias"] });
      qc.invalidateQueries({ queryKey: ["stock"] });
      solicitudPreviewActivaRef.current = null;
      setPreviewEnCurso(false);
      setErrorMensaje(null);
      setVistaPrevia(null);
      setResultado(res);
    },
    onError: (e) => {
      setErrorMensaje(e instanceof ApiError ? e.message : "No se pudo confirmar el recuento.");
    },
  });

  const vistaPreviaVigente = vistaPrevia !== null && vistaPrevia.version === versionDatos;
  const previa = vistaPreviaVigente ? vistaPrevia.resultado : null;

  const lanzarPrevia = () => {
    if (renglonesContados.length === 0 || previewEnCurso || confirmarMut.isPending) return;
    const id = ++secuenciaPreviewRef.current;
    const version = versionDatosRef.current;
    const carga: CargaRecuentoInsumos = {
      fecha,
      renglones: renglonesContados.map((r) => ({ ...r })),
    };
    solicitudPreviewActivaRef.current = id;
    setPreviewEnCurso(true);
    setVistaPrevia(null);
    setErrorMensaje(null);
    previsualizarMut.mutate({ id, version, carga });
  };

  const lanzarConfirmar = () => {
    if (!vistaPrevia || vistaPrevia.version !== versionDatosRef.current || previewEnCurso || confirmarMut.isPending) return;
    const motivoLimpio = motivo.trim();
    if (!motivoLimpio) return;
    setErrorMensaje(null);
    confirmarMut.mutate({ carga: vistaPrevia.carga, motivoConfirmado: motivoLimpio });
  };

  const reiniciar = () => {
    if (idUsuario != null) borrarBorrador(idUsuario);
    setRecuperado(null);
    setCantidades({});
    setMotivo("");
    invalidarPrevia();
    existenciasQ.refetch();
  };

  const asignarCantidad = (idProducto: number, valor: number | null) => {
    setCantidades((prev) => {
      const next = { ...prev };
      if (valor == null) {
        delete next[idProducto];
      } else {
        next[idProducto] = Math.max(0, valor);
      }
      return next;
    });
    invalidarPrevia();
  };

  return (
    <main className="mx-auto w-full max-w-lg px-3 py-3 sm:px-4">
      <PageHeader titulo="Recuento de insumos" volver={esCampo ? undefined : "/produccion/stock/recuentos"} />

      {recuperado && !resultado && (
        <div className="mb-3 space-y-2 rounded-md border border-border bg-surface-sunken p-3 text-sm">
          <p>
            Se recuperó un recuento sin confirmar, guardado el {horaBorrador(recuperado.guardado)}, con{" "}
            {formatNumero(recuperado.productos)} {recuperado.productos === 1 ? "producto contado" : "productos contados"}.
            Seguí cargando y confirmalo con «Ver diferencias».
          </p>
          <div className="flex gap-2">
            <button type="button" onClick={() => setRecuperado(null)}
              className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm min-h-[44px] flex-1">
              Seguir con este
            </button>
            <button type="button"
              onClick={() => { if (window.confirm("¿Descartar el recuento guardado? Se borran las cantidades cargadas.")) reiniciar(); }}
              className="min-h-[44px] flex-1 rounded-md border border-border px-3 py-2">
              Descartar
            </button>
          </div>
        </div>
      )}

      {existenciasQ.isLoading ? (
        <LoadingState rows={8} />
      ) : existenciasQ.isError ? (
        <ErrorState
          message="No se pudieron cargar las existencias de insumos."
          onRetry={() => existenciasQ.refetch()}
        />
      ) : resultado ? (
        <section className="space-y-3 rounded-lg border border-status-success bg-status-success-bg p-4">
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-status-success">Recuento confirmado</h2>
            <p className="text-sm text-ink-primary">
              Fecha {formatFecha(resultado.fecha ?? fecha)} · Faltantes: {formatNumero(resultado.faltante)} · Sobrantes:{" "}
              {formatNumero(resultado.sobrante)} · Sin diferencia: {formatNumero(resultado.sinDiferencia)}.
            </p>
            <p className="text-sm text-ink-secondary">
              Órdenes ajustadas: {formatNumero(resultado.ajustesOrden)}
              {resultado.sinImputar > 0
                ? ` · Productos sin órdenes para repartir: ${formatNumero(resultado.sinImputar)}`
                : ""}
              .
            </p>
          </div>
          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={reiniciar}
              className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
            >
              Cargar otro recuento
            </button>
            {!esCampo && (
              <Link
                href="/produccion/stock"
                className="flex min-h-[44px] w-full items-center justify-center rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-ink-primary"
              >
                Volver a Recuentos
              </Link>
            )}
          </div>
        </section>
      ) : previa ? (
        /* Paso 2: Vista previa vigente (con snapshot congelado) + motivo obligatorio para confirmar */
        <div className="space-y-3">
          <section className="space-y-2 rounded-lg border border-border bg-surface p-3">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-base font-semibold text-ink-primary">Vista previa del recuento</h2>
              <span className="text-xs text-ink-secondary">{formatFecha(previa.fecha)}</span>
            </div>
            <p className="text-xs text-ink-secondary">
              Todavía no se guardó nada. Revisá las diferencias y las órdenes que reciben el ajuste antes de confirmar.
            </p>
            <div className="grid grid-cols-3 gap-2 rounded-md bg-surface-sunken/70 p-2.5 text-center">
              <div className="min-w-0">
                <div className="text-[11px] uppercase tracking-wide text-ink-muted">Faltantes</div>
                <div className="font-data text-base font-semibold text-status-danger">
                  {formatNumero(previa.resumen.faltante)}
                </div>
              </div>
              <div className="min-w-0">
                <div className="text-[11px] uppercase tracking-wide text-ink-muted">Sobrantes</div>
                <div className="font-data text-base font-semibold text-status-warning">
                  {formatNumero(previa.resumen.sobrante)}
                </div>
              </div>
              <div className="min-w-0">
                <div className="text-[11px] uppercase tracking-wide text-ink-muted">Iguales</div>
                <div className="font-data text-base font-semibold text-status-success">
                  {formatNumero(previa.resumen.sinDiferencia)}
                </div>
              </div>
            </div>
          </section>

          <section className="space-y-3">
            {previa.renglones.map((r) => {
              const dif = r.diferencia ?? 0;
              const u = r.unidadBase ? ` ${r.unidadBase}` : "";
              const badgeCls =
                r.estado === "faltante"
                  ? "bg-status-danger-bg text-status-danger"
                  : r.estado === "sobrante"
                    ? "bg-status-warning-bg text-status-warning"
                    : "bg-status-success-bg text-status-success";
              const etiqueta =
                r.estado === "faltante"
                  ? "Faltante"
                  : r.estado === "sobrante"
                    ? "Sobrante"
                    : "Sin diferencia";

              return (
                <article
                  key={`${r.idProducto ?? r.fila}`}
                  className="space-y-2 rounded-lg border border-border bg-surface p-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="min-w-0 flex-1 text-sm font-semibold text-ink-primary break-words">{r.producto}</h3>
                    <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${badgeCls}`}>
                      {etiqueta}
                    </span>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div className="min-w-0">
                      <span className="block text-ink-muted">Sistema</span>
                      <span className="font-data font-medium text-ink-primary">
                        {r.sistema != null ? `${formatNumero(r.sistema, { max: 2 })}${u}` : "—"}
                      </span>
                    </div>
                    <div className="min-w-0">
                      <span className="block text-ink-muted">Contado</span>
                      <span className="font-data font-medium text-ink-primary">
                        {formatNumero(r.contada, { max: 2 })}
                        {u}
                      </span>
                    </div>
                    <div className="min-w-0">
                      <span className="block text-ink-muted">Diferencia</span>
                      <span
                        className={`font-data font-semibold ${
                          dif < 0 ? "text-status-danger" : dif > 0 ? "text-status-warning" : "text-status-success"
                        }`}
                      >
                        {dif > 0 ? "+" : ""}
                        {formatNumero(dif, { max: 2 })}
                        {u}
                      </span>
                    </div>
                  </div>

                  {r.ordenes.length > 0 && (
                    <div className="rounded-md bg-surface-sunken/70 p-2 text-xs">
                      <p className="font-medium text-ink-primary">Órdenes que reciben el ajuste:</p>
                      <ul className="mt-1 space-y-1 text-ink-secondary">
                        {r.ordenes.map((o) => (
                          <li key={o.idOrdenInsumo} className="flex items-center justify-between gap-2">
                            <span className="min-w-0 truncate">
                              Orden {o.idOrdenTrabajo} · {formatFecha(o.fecha)}
                            </span>
                            <span className="shrink-0 font-data font-medium text-ink-primary">
                              {o.ajuste > 0 ? "+" : ""}
                              {formatNumero(o.ajuste, { max: 2 })}
                              {u}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {Math.abs(r.sinImputar) > 0.005 && (
                    <p className="rounded-md bg-status-warning-bg px-2.5 py-1.5 text-xs text-ink-primary">
                      Sin órdenes en el período: {r.sinImputar > 0 ? "+" : ""}
                      {formatNumero(r.sinImputar, { max: 2 })}
                      {u} queda sin imputar
                      {r.sinImputar > 0 && r.costoPromedio
                        ? `, valuado a $ ${formatNumero(r.costoPromedio, { min: 2, max: 2 })}${u ? ` por ${u.trim()}` : ""}${r.origenCosto === "ultimaCompra" ? " (precio de la última compra)" : ""}`
                        : r.sinImputar > 0
                          ? ", sin precio: no hay compras anteriores"
                          : ""}
                      .
                    </p>
                  )}

                  {r.revisar && r.porcentajeAjuste != null && (
                    <p className="text-xs font-medium text-status-warning">
                      El ajuste representa {formatNumero(Math.abs(r.porcentajeAjuste), { max: 1 })} % de lo usado en el
                      período: conviene revisarlo.
                    </p>
                  )}
                </article>
              );
            })}
          </section>

          <section className="rounded-lg border border-border bg-surface p-3">
            <label className="block text-sm font-medium text-ink-primary">
              Motivo del recuento (obligatorio)
              <textarea
                value={motivo}
                onChange={(e) => {
                  setMotivo(e.target.value);
                  setErrorMensaje(null);
                }}
                rows={2}
                maxLength={255}
                placeholder="Ej.: Recuento físico de depósito…"
                className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
              />
            </label>
          </section>

          {errorMensaje && (
            <div className="rounded-md border border-status-danger bg-status-danger-bg p-3 text-sm text-status-danger break-words">
              {errorMensaje}
            </div>
          )}

          {soloLectura ? (
            <p className="rounded-md border border-border bg-surface-sunken p-3 text-sm text-ink-secondary">
              Tu usuario es de solo lectura y no puede confirmar recuentos.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={!vistaPreviaVigente || !motivo.trim() || previewEnCurso || confirmarMut.isPending}
                onClick={lanzarConfirmar}
                className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
              >
                {confirmarMut.isPending ? "Confirmando…" : "Confirmar recuento"}
              </button>
              <button
                type="button"
                disabled={confirmarMut.isPending}
                onClick={invalidarPrevia}
                className="min-h-[44px] w-full rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-ink-primary"
              >
                Volver a editar cantidades
              </button>
            </div>
          )}
        </div>
      ) : (
        /* Paso 1: Carga de cantidades por producto */
        <div className="space-y-3">
          <section className="space-y-3 rounded-lg border border-border bg-surface p-3">
            <label className="block text-sm font-medium text-ink-primary">
              Fecha del recuento
              <input
                type="date"
                value={fecha}
                onChange={(e) => {
                  const siguiente = e.target.value || hoyIso();
                  if (siguiente !== fecha) {
                    setFecha(siguiente);
                    invalidarPrevia();
                  }
                }}
                className="mt-1 block min-h-[44px] w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
              />
            </label>

            <label className="block text-sm font-medium text-ink-primary">
              Buscar insumo
              <input
                type="search"
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
                placeholder="Nombre o principio activo…"
                className="mt-1 min-h-[44px] w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
              />
            </label>

            <div>
              <span className="block text-xs font-medium uppercase tracking-wide text-ink-muted">Tipo</span>
              <div className="-mx-1 mt-1.5 flex gap-1.5 overflow-x-auto px-1 pb-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0">
                <button
                  type="button"
                  onClick={() => setTipoFiltro("")}
                  className={`min-h-[36px] shrink-0 whitespace-nowrap rounded-full border px-3 py-1 text-xs font-medium ${
                    tipoFiltro === ""
                      ? "border-finance bg-finance-light text-finance"
                      : "border-border bg-surface text-ink-secondary"
                  }`}
                >
                  Todos
                </button>
                {hayAgroquimicos && (
                  <button
                    type="button"
                    onClick={() => setTipoFiltro(FILTRO_AGRO)}
                    className={`min-h-[36px] shrink-0 whitespace-nowrap rounded-full border px-3 py-1 text-xs font-medium ${
                      tipoFiltro === FILTRO_AGRO
                        ? "border-finance bg-finance-light text-finance"
                        : "border-border bg-surface text-ink-secondary"
                    }`}
                  >
                    Agroquímicos
                  </button>
                )}
                {tiposDisponibles.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setTipoFiltro(t)}
                    className={`min-h-[36px] shrink-0 whitespace-nowrap rounded-full border px-3 py-1 text-xs font-medium ${
                      tipoFiltro === t
                        ? "border-finance bg-finance-light text-finance"
                        : "border-border bg-surface text-ink-secondary"
                    }`}
                  >
                    {t}
                  </button>
                ))}
                {renglonesContados.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setTipoFiltro(FILTRO_CONTADOS)}
                    className={`min-h-[36px] shrink-0 whitespace-nowrap rounded-full border px-3 py-1 text-xs font-medium ${
                      tipoFiltro === FILTRO_CONTADOS
                        ? "border-finance bg-finance-light text-finance"
                        : "border-border bg-surface text-ink-secondary"
                    }`}
                  >
                    Contados ({renglonesContados.length})
                  </button>
                )}
              </div>
            </div>

            <label className="flex min-h-[44px] items-center gap-3 text-sm text-ink-secondary">
              <input
                type="checkbox"
                checked={incluirSinStock}
                onChange={(e) => setIncluirSinStock(e.target.checked)}
                className="h-5 w-5 shrink-0"
              />
              Incluir productos sin existencia actual
            </label>
          </section>

          <section className="space-y-2">
            <div className="flex items-baseline justify-between gap-2 px-1 text-xs text-ink-secondary">
              <span>{productosFiltrados.length} productos</span>
              <span className="font-medium text-finance">
                {renglonesContados.length} {renglonesContados.length === 1 ? "contado" : "contados"}
              </span>
            </div>

            {productosFiltrados.length === 0 ? (
              <p className="rounded-lg border border-border bg-surface p-4 text-sm text-ink-secondary">
                No hay productos para ese filtro.
              </p>
            ) : (
              <ul className="space-y-2">
                {productosFiltrados.map((p) => {
                  const valor = cantidades[p.idProducto] ?? null;
                  const unidad = p.unidadBase ?? "";
                  const dif = valor != null ? Math.round((valor - p.existencia) * 10000) / 10000 : null;
                  return (
                    <li
                      key={p.idProducto}
                      className={`rounded-lg border bg-surface p-3 ${
                        valor != null ? "border-finance/60" : "border-border"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="text-sm font-medium text-ink-primary break-words">{p.producto}</div>
                          <div className="mt-0.5 text-xs text-ink-secondary break-words">
                            {p.tipo ? `${p.tipo} · ` : ""}
                            Sistema:{" "}
                            <span className="font-data font-medium text-ink-primary">
                              {formatNumero(p.existencia, { max: 2 })}
                              {unidad ? ` ${unidad}` : ""}
                            </span>
                            {dif != null && Math.abs(dif) > 0.005 && (
                              <span
                                className={`font-data font-medium ${
                                  dif < 0 ? "text-status-danger" : "text-status-warning"
                                }`}
                              >
                                {" "}
                                ({dif > 0 ? "+" : ""}
                                {formatNumero(dif, { max: 2 })})
                              </span>
                            )}
                          </div>
                        </div>
                        {!soloLectura && valor == null && p.existencia >= 0 && (
                          <button
                            type="button"
                            onClick={() => asignarCantidad(p.idProducto, Math.max(0, Math.round(p.existencia * 100) / 100))}
                            className="min-h-[40px] shrink-0 rounded-md border border-border px-3 text-sm text-ink-secondary hover:bg-surface-sunken"
                          >
                            Igual
                          </button>
                        )}
                      </div>

                      <div
                        className="mt-2 flex items-center gap-2"
                        onInput={invalidarPrevia}
                        onPaste={invalidarPrevia}
                      >
                        <NumberInput
                          value={valor}
                          onChange={(v) => asignarCantidad(p.idProducto, v)}
                          maxDecimales={2}
                          disabled={soloLectura}
                          placeholder="Cantidad contada"
                          className="min-h-[44px] min-w-0 flex-1 rounded-md border border-border bg-surface px-3 py-2 text-right font-data text-base text-ink-primary"
                        />
                        {unidad && (
                          <span className="shrink-0 text-xs font-medium text-ink-secondary">{unidad}</span>
                        )}
                        {valor != null && !soloLectura && (
                          <button
                            type="button"
                            aria-label={`Borrar conteo de ${p.producto}`}
                            onClick={() => asignarCantidad(p.idProducto, null)}
                            className="flex min-h-[44px] min-w-[36px] shrink-0 items-center justify-center rounded-md border border-border text-sm text-ink-muted hover:bg-surface-sunken"
                          >
                            ×
                          </button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          {errorMensaje && (
            <div className="rounded-md border border-status-danger bg-status-danger-bg p-3 text-sm text-status-danger break-words">
              {errorMensaje}
            </div>
          )}

          {soloLectura ? (
            <p className="rounded-md border border-border bg-surface-sunken p-3 text-sm text-ink-secondary">
              Tu usuario es de solo lectura y no puede cargar recuentos.
            </p>
          ) : (
            <button
              type="button"
              disabled={renglonesContados.length === 0 || previewEnCurso || confirmarMut.isPending}
              onClick={lanzarPrevia}
              className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
            >
              {previewEnCurso
                ? "Calculando diferencias…"
                : `Ver diferencias (${renglonesContados.length})`}
            </button>
          )}
        </div>
      )}
    </main>
  );
}
