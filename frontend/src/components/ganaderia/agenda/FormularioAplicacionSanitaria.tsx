"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { NumberInput } from "@/components/ui/NumberInput";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  cerrarTareaTrabajo,
  fetchCategoriasHacienda,
  fetchEstablecimientos,
  fetchFrascos,
  fetchProductosSanitarios,
  registrarAplicacion,
  type Frasco,
  type TareaAgenda,
} from "@/services/ganaderiaApi";

function hoyIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

interface RenglonAplicacion {
  clave: number;
  categoria: number | null;
  dueno: "propio" | "tercero";
  cabezas: number | null;
  dosisPropia: boolean;
}

interface PendienteConfirmar {
  mensaje: string;
  faltantes: string[];
}

interface ResultadoAplicacion {
  dosis: number;
  bajaStock: boolean;
  carenciaDias?: number | null;
  recuperoAFacturar: boolean;
  producto: string;
  serie: string;
  totalCabezas: number;
}

const campoCls = "w-full min-h-[44px] rounded-md border border-border bg-surface px-3 py-2 text-base text-ink-primary";

/** 052 FR-017 / T082: carga rápida de aplicación sanitaria desde el celular (una columna, sin scroll horizontal). */
export function FormularioAplicacionSanitaria({ tarea, alCerrar }: { tarea?: TareaAgenda; alCerrar?: () => void }) {
  const duenoAgenda = tarea?.alcance === "terceros" ? "tercero" : "propio";
  const { usuario } = useAuth();
  const qc = useQueryClient();
  const soloLectura = usuario?.rol === "Lectura";

  const frascosQ = useQuery({ queryKey: ["sanidad", "frascos"], queryFn: fetchFrascos });
  const productosQ = useQuery({ queryKey: ["sanidad", "productos"], queryFn: fetchProductosSanitarios });
  const catsQ = useQuery({ queryKey: ["ganaderia", "categorias"], queryFn: fetchCategoriasHacienda });
  const estsQ = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos });

  const [fecha, setFecha] = useState(hoyIso);
  const [establecimientoSel, setEstablecimientoSel] = useState<number | null>(tarea?.idEstablecimiento ?? null);
  const [idFrasco, setIdFrasco] = useState<number | null>(null);
  const [busquedaFrasco, setBusquedaFrasco] = useState("");
  const seqRef = useRef(1);
  const [detalle, setDetalle] = useState<RenglonAplicacion[]>([
    { clave: 1, categoria: tarea?.idCategoria ?? null, dueno: duenoAgenda, cabezas: tarea?.cabezas ?? null, dosisPropia: false },
  ]);
  const [motivoVencido, setMotivoVencido] = useState("");
  const [nota, setNota] = useState("");
  const [pendienteConfirmar, setPendienteConfirmar] = useState<PendienteConfirmar | null>(null);
  const [errorMensaje, setErrorMensaje] = useState<string | null>(null);
  const [resultado, setResultado] = useState<ResultadoAplicacion | null>(null);

  const establecimientos = estsQ.data?.items ?? [];
  const establecimiento = establecimientoSel ?? establecimientos[0]?.id ?? null;
  const categorias = catsQ.data?.items ?? [];

  const frascosActivos = useMemo<Frasco[]>(() => {
    const lista = (frascosQ.data?.items ?? []).filter((f) => !f.anulado);
    return [...lista].sort((a, b) => {
      const aDisp = a.dosisDisponibles > 0 ? 0 : 1;
      const bDisp = b.dosisDisponibles > 0 ? 0 : 1;
      if (aDisp !== bDisp) return aDisp - bDisp;
      return a.vencimiento.localeCompare(b.vencimiento);
    });
  }, [frascosQ.data]);

  const frascosFiltrados = useMemo(() => {
    const q = busquedaFrasco.trim().toLowerCase();
    if (!q) return frascosActivos;
    return frascosActivos.filter(
      (f) =>
        (f.producto ?? "").toLowerCase().includes(q) ||
        f.serie.toLowerCase().includes(q) ||
        (f.nroSenasa ?? "").toLowerCase().includes(q),
    );
  }, [frascosActivos, busquedaFrasco]);

  const frascoSeleccionado = useMemo(
    () => frascosActivos.find((f) => f.idFrasco === idFrasco) ?? null,
    [frascosActivos, idFrasco],
  );

  const productoSeleccionado = useMemo(() => {
    if (!frascoSeleccionado) return null;
    return (productosQ.data?.items ?? []).find((p) => p.idProducto === frascoSeleccionado.idProducto) ?? null;
  }, [frascoSeleccionado, productosQ.data]);

  const frascoVencido = Boolean(frascoSeleccionado && frascoSeleccionado.vencimiento < fecha);

  const dosisEstimadas = useMemo(() => {
    if (!productoSeleccionado) return null;
    const total = detalle.reduce((acc, r) => {
      const usaPropio = tarea ? tarea.alcance === "propia" : r.dueno === "propio" || r.dosisPropia;
      if (!usaPropio || !r.cabezas || r.cabezas <= 0) return acc;
      return acc + r.cabezas * productoSeleccionado.dosisPorCabeza;
    }, 0);
    return Math.round(total * 1000) / 1000;
  }, [detalle, productoSeleccionado, tarea]);

  const limpiarEstado = () => {
    setPendienteConfirmar(null);
    setErrorMensaje(null);
    setResultado(null);
  };

  const renglonesValidos = detalle.length > 0 && detalle.every((r) => r.categoria != null && r.cabezas != null && r.cabezas > 0);
  const faltaMotivoVencido = frascoVencido && !motivoVencido.trim();
  const puedeEnviar = !soloLectura && frascoSeleccionado != null && establecimiento != null && renglonesValidos && !faltaMotivoVencido;

  const guardar = useMutation<{ dosis?: number; bajaStock?: boolean; recuperoAFacturar?: boolean;
    carenciaDias?: number | null }, Error, boolean>({
    mutationFn: (confirmar: boolean) => {
      const aplicacion = {
        fecha,
        establecimiento: establecimiento!,
        idFrasco: frascoSeleccionado!.idFrasco,
        confirmar,
        motivoVencido: frascoVencido ? motivoVencido.trim() || null : null,
        nota: nota.trim() || null,
        detalle: detalle.map((r) => ({
          categoria: r.categoria!,
          dueno: tarea ? duenoAgenda : r.dueno,
          cabezas: Math.trunc(r.cabezas!),
          dosisPropia: !tarea && r.dueno === "tercero" ? r.dosisPropia : false,
        })),
      };
      return tarea ? cerrarTareaTrabajo(tarea.idTarea, { aplicacion }) : registrarAplicacion(aplicacion);
    },
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["sanidad"] });
      qc.invalidateQueries({ queryKey: ["ganaderia"] });
      if (tarea) qc.invalidateQueries({ queryKey: ["agenda"] });
      const totalCabezas = detalle.reduce((acc, r) => acc + Math.trunc(r.cabezas ?? 0), 0);
      setPendienteConfirmar(null);
      setErrorMensaje(null);
      setResultado({
        dosis: res.dosis ?? 0,
        carenciaDias: res.carenciaDias,
        bajaStock: Boolean(res.bajaStock),
        recuperoAFacturar: Boolean(res.recuperoAFacturar),
        producto: frascoSeleccionado?.producto ?? "Producto",
        serie: frascoSeleccionado?.serie ?? "",
        totalCabezas,
      });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) {
        const faltantes = Array.isArray(e.detalle?.faltantes) ? e.detalle.faltantes.map(String) : [];
        if (faltantes.length > 0) {
          setPendienteConfirmar({ mensaje: e.message, faltantes });
          setErrorMensaje(null);
          return;
        }
      }
      setPendienteConfirmar(null);
      setErrorMensaje(e instanceof ApiError ? e.message : "No se pudo registrar la aplicación.");
    },
  });

  const cargarOtra = () => {
    seqRef.current += 1;
    setIdFrasco(null);
    setDetalle([{ clave: seqRef.current, categoria: null, dueno: duenoAgenda, cabezas: null, dosisPropia: false }]);
    setMotivoVencido("");
    setNota("");
    limpiarEstado();
  };

  const actualizarRenglon = (clave: number, cambio: Partial<RenglonAplicacion>) => {
    setDetalle((prev) => prev.map((r) => (r.clave === clave ? { ...r, ...cambio } : r)));
    limpiarEstado();
  };

  const agregarRenglon = () => {
    seqRef.current += 1;
    setDetalle((prev) => [
      ...prev,
      { clave: seqRef.current, categoria: null, dueno: duenoAgenda, cabezas: null, dosisPropia: false },
    ]);
    limpiarEstado();
  };

  const quitarRenglon = (clave: number) => {
    setDetalle((prev) => (prev.length > 1 ? prev.filter((r) => r.clave !== clave) : prev));
    limpiarEstado();
  };

  const cargando = frascosQ.isLoading || catsQ.isLoading || estsQ.isLoading;
  const hayErrorCarga = frascosQ.isError || catsQ.isError || estsQ.isError;

  return (
    <main className="mx-auto w-full max-w-lg px-3 py-3 sm:px-4">
      {!tarea && <PageHeader titulo="Aplicar sanidad" volver="/ganaderia/sanidad" />}

      {cargando ? (
        <LoadingState rows={6} />
      ) : hayErrorCarga ? (
        <ErrorState
          message="No se pudieron cargar los frascos o los datos de campo."
          onRetry={() => {
            frascosQ.refetch();
            catsQ.refetch();
            estsQ.refetch();
          }}
        />
      ) : resultado ? (
        <section className="space-y-3 rounded-lg border border-status-success bg-status-success-bg p-4">
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-status-success">Aplicación registrada</h2>
            <p className="text-sm text-ink-primary break-words">
              {resultado.producto} (serie {resultado.serie}) · {formatNumero(resultado.totalCabezas)} cabezas ·{" "}
              {formatNumero(resultado.dosis, { max: 2 })} dosis aplicadas.
            </p>
            <p className="text-sm text-ink-secondary">
              {resultado.bajaStock
                ? "El stock de insumos quedó descontado en Ganadería."
                : "Sin descuento de stock propio."}
            </p>
            {resultado.carenciaDias == null && (
              <p className="text-sm text-status-warning">Falta confirmar el plazo de retiro de esta aplicación.</p>
            )}
            {resultado.recuperoAFacturar && (
              <p className="text-sm font-medium text-status-warning">
                Se registró recupero a facturar por dosis propia aplicada a hacienda de terceros.
              </p>
            )}
          </div>
          {tarea ? <button type="button" onClick={alCerrar} className="flex min-h-[44px] w-full items-center justify-center rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-ink-primary">Volver a la agenda</button> : (
          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={cargarOtra}
              className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
            >
              Cargar otra aplicación
            </button>
            <Link
              href="/ganaderia/sanidad"
              className="flex min-h-[44px] w-full items-center justify-center rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-ink-primary"
            >
              Ir a Sanidad animal
            </Link>
          </div>)}
        </section>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (puedeEnviar && !guardar.isPending) guardar.mutate(false);
          }}
        >
          {/* 1. Fecha y establecimiento */}
          <section className="space-y-3 rounded-lg border border-border bg-surface p-3">
            <label className="block text-sm font-medium text-ink-primary">
              Fecha de aplicación
              <input
                type="date"
                value={fecha}
                onChange={(e) => {
                  setFecha(e.target.value || hoyIso());
                  limpiarEstado();
                }}
                required
                className="mt-1 block min-h-[44px] w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
              />
            </label>

            <div>
              <span className="block text-sm font-medium text-ink-primary">Establecimiento</span>
              {establecimientos.length === 0 ? (
                <p className="mt-1 text-sm text-ink-secondary">Sin establecimientos disponibles.</p>
              ) : establecimientos.length <= 4 ? (
                <div className="mt-1 grid grid-cols-2 gap-2" role="radiogroup" aria-label="Establecimiento">
                  {establecimientos.map((est) => {
                    const activo = establecimiento === est.id;
                    return (
                      <button
                        key={est.id}
                        type="button"
                        role="radio"
                        aria-checked={activo}
                        onClick={() => {
                          setEstablecimientoSel(est.id);
                          limpiarEstado();
                        }}
                        className={`min-h-[44px] rounded-md border px-3 py-2 text-sm font-medium transition-colors break-words ${
                          activo
                            ? "border-finance bg-finance-light text-finance"
                            : "border-border bg-surface text-ink-primary hover:bg-surface-sunken"
                        }`}
                      >
                        {est.nombre}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <select
                  value={establecimiento ?? ""}
                  onChange={(e) => {
                    setEstablecimientoSel(e.target.value ? Number(e.target.value) : null);
                    limpiarEstado();
                  }}
                  className={`mt-1 ${campoCls}`}
                >
                  {establecimientos.map((est) => (
                    <option key={est.id} value={est.id}>
                      {est.nombre}
                    </option>
                  ))}
                </select>
              )}
            </div>
          </section>

          {/* 2. Selección de frasco */}
          <section className="space-y-2 rounded-lg border border-border bg-surface p-3">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink-primary">Frasco</h2>
              <span className="text-xs text-ink-muted">{frascosActivos.length} disponibles</span>
            </div>

            {frascosActivos.length > 6 && (
              <input
                type="search"
                value={busquedaFrasco}
                onChange={(e) => setBusquedaFrasco(e.target.value)}
                placeholder="Buscar por producto o serie…"
                aria-label="Buscar frasco"
                className={campoCls}
              />
            )}

            {frascosActivos.length === 0 ? (
              <div className="space-y-2 rounded-md border border-border bg-surface-sunken p-3 text-sm text-ink-secondary">
                <p>No hay frascos cargados todavía.</p>
                <Link href="/ganaderia/sanidad" className="inline-block font-medium text-finance underline">
                  Cargar frasco en Sanidad
                </Link>
              </div>
            ) : frascosFiltrados.length === 0 ? (
              <p className="py-2 text-sm text-ink-secondary">Ningún frasco coincide con esa búsqueda.</p>
            ) : (
              <div className="space-y-2" role="radiogroup" aria-label="Elegí un frasco">
                {frascosFiltrados.map((f) => {
                  const seleccionado = idFrasco === f.idFrasco;
                  const vencido = f.vencimiento < fecha;
                  const sinDosis = f.dosisDisponibles <= 0;
                  return (
                    <button
                      key={f.idFrasco}
                      type="button"
                      role="radio"
                      aria-checked={seleccionado}
                      onClick={() => {
                        setIdFrasco(f.idFrasco);
                        limpiarEstado();
                      }}
                      className={`w-full rounded-md border p-3 text-left transition-colors ${
                        seleccionado
                          ? "border-finance bg-finance-light ring-1 ring-finance"
                          : "border-border bg-surface hover:bg-surface-sunken"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="min-w-0 flex-1 text-base font-medium text-ink-primary break-words">
                          {f.producto ?? "Producto sin nombre"}
                        </span>
                        {vencido && (
                          <span className="shrink-0 rounded-full bg-status-danger-bg px-2 py-0.5 text-xs font-semibold text-status-danger">
                            Vencido
                          </span>
                        )}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-secondary">
                        <span>Serie {f.serie}</span>
                        {f.nroSenasa && <span>SENASA {f.nroSenasa}</span>}
                        <span className={vencido ? "font-medium text-status-danger" : ""}>
                          Vence {formatFecha(f.vencimiento)}
                        </span>
                      </div>
                      <div
                        className={`mt-1 text-sm font-data font-medium ${
                          sinDosis ? "text-status-danger" : "text-ink-primary"
                        }`}
                      >
                        {formatNumero(f.dosisDisponibles, { max: 2 })} dosis disponibles
                      </div>
                    </button>
                  );
                })}
              </div>
            )}

            {frascoVencido && frascoSeleccionado && (
              <div className="mt-2 space-y-2 rounded-md border border-status-warning bg-status-warning-bg p-3">
                <p className="text-sm font-medium text-ink-primary">
                  Frasco vencido el {formatFecha(frascoSeleccionado.vencimiento)}. Para aplicarlo igual, indicá el motivo.
                </p>
                <label className="block text-sm text-ink-primary">
                  Motivo de uso de frasco vencido (obligatorio)
                  <textarea
                    value={motivoVencido}
                    onChange={(e) => {
                      setMotivoVencido(e.target.value);
                      limpiarEstado();
                    }}
                    rows={2}
                    maxLength={300}
                    required
                    placeholder="Por ejemplo: autorización veterinaria…"
                    className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
                  />
                </label>
              </div>
            )}
          </section>

          {/* 3. Categorías y cabezas */}
          <section className="space-y-3 rounded-lg border border-border bg-surface p-3">
            <h2 className="text-sm font-semibold text-ink-primary">Hacienda aplicada</h2>

            {detalle.map((r, idx) => (
              <div key={r.clave} className="space-y-3 rounded-md border border-border bg-surface-sunken/40 p-3">
                {detalle.length > 1 && (
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                      Grupo {idx + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => quitarRenglon(r.clave)}
                      className="min-h-[36px] px-2 text-sm font-medium text-status-danger"
                    >
                      Quitar
                    </button>
                  </div>
                )}

                <label className="block text-sm font-medium text-ink-primary">
                  Categoría
                  <select
                    value={r.categoria ?? ""}
                    onChange={(e) =>
                      actualizarRenglon(r.clave, {
                        categoria: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                    required
                    className={`mt-1 ${campoCls}`}
                  >
                    <option value="">Elegí una categoría</option>
                    {categorias.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.nombre}
                      </option>
                    ))}
                  </select>
                </label>

                {!tarea && <div>
                  <span className="block text-sm font-medium text-ink-primary">Dueño</span>
                  <div className="mt-1 grid grid-cols-2 gap-2" role="radiogroup" aria-label="Dueño de la hacienda">
                    <button
                      type="button"
                      role="radio"
                      aria-checked={r.dueno === "propio"}
                      onClick={() => actualizarRenglon(r.clave, { dueno: "propio", dosisPropia: false })}
                      className={`min-h-[44px] rounded-md border px-3 py-2 text-sm font-medium ${
                        r.dueno === "propio"
                          ? "border-finance bg-finance-light text-finance"
                          : "border-border bg-surface text-ink-primary"
                      }`}
                    >
                      Propia
                    </button>
                    <button
                      type="button"
                      role="radio"
                      aria-checked={r.dueno === "tercero"}
                      onClick={() => actualizarRenglon(r.clave, { dueno: "tercero" })}
                      className={`min-h-[44px] rounded-md border px-3 py-2 text-sm font-medium ${
                        r.dueno === "tercero"
                          ? "border-finance bg-finance-light text-finance"
                          : "border-border bg-surface text-ink-primary"
                      }`}
                    >
                      De terceros
                    </button>
                  </div>
                </div>}

                {!tarea && r.dueno === "tercero" && (
                  <label className="flex min-h-[44px] items-center gap-3 rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink-primary">
                    <input
                      type="checkbox"
                      checked={r.dosisPropia}
                      onChange={(e) => actualizarRenglon(r.clave, { dosisPropia: e.target.checked })}
                      className="h-5 w-5 shrink-0"
                    />
                    <span>Usó dosis propia (recupero a facturar)</span>
                  </label>
                )}

                <label className="block text-sm font-medium text-ink-primary">
                  Cabezas
                  <NumberInput
                    value={r.cabezas}
                    onChange={(v) =>
                      actualizarRenglon(r.clave, {
                        cabezas: v == null ? null : Math.max(0, Math.trunc(v)),
                      })
                    }
                    maxDecimales={0}
                    placeholder="0"
                    required
                    className={`mt-1 text-right font-data ${campoCls}`}
                  />
                </label>
              </div>
            ))}

            <button
              type="button"
              onClick={agregarRenglon}
              className="min-h-[44px] w-full rounded-md border border-finance bg-surface px-4 py-2 text-sm font-medium text-finance hover:bg-finance-light"
            >
              + Agregar otra categoría
            </button>

            {frascoSeleccionado && dosisEstimadas != null && dosisEstimadas > 0 && (
              <div className="rounded-md bg-surface-sunken px-3 py-2 text-sm text-ink-secondary">
                Dosis estimadas del frasco:{" "}
                <strong className="font-data text-ink-primary">
                  {formatNumero(dosisEstimadas, { max: 2 })} {productoSeleccionado?.unidadDosis ?? "dosis"}
                </strong>
                {dosisEstimadas > frascoSeleccionado.dosisDisponibles && (
                  <span className="mt-0.5 block text-xs font-medium text-status-warning">
                    Supera las {formatNumero(frascoSeleccionado.dosisDisponibles, { max: 2 })} dosis disponibles del
                    frasco: te va a pedir confirmación antes de guardar.
                  </span>
                )}
              </div>
            )}
          </section>

          {/* 4. Nota opcional */}
          <section className="rounded-lg border border-border bg-surface p-3">
            <label className="block text-sm font-medium text-ink-primary">
              Nota (opcional)
              <textarea
                value={nota}
                onChange={(e) => {
                  setNota(e.target.value);
                  limpiarEstado();
                }}
                rows={2}
                maxLength={300}
                placeholder="Observaciones de campo…"
                className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
              />
            </label>
          </section>

          {errorMensaje && (
            <div className="rounded-md border border-status-danger bg-status-danger-bg p-3 text-sm text-status-danger break-words">
              {errorMensaje}
            </div>
          )}

          {pendienteConfirmar && (
            <div className="space-y-3 rounded-lg border border-status-warning bg-status-warning-bg p-4">
              <p className="text-sm font-semibold text-ink-primary">{pendienteConfirmar.mensaje}</p>
              <ul className="list-disc space-y-1 pl-5 text-sm text-ink-primary break-words">
                {pendienteConfirmar.faltantes.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
              <p className="text-xs text-ink-secondary">
                Si confirmás, la aplicación se registra igual y el saldo quedará negativo.
              </p>
              <button
                type="button"
                disabled={guardar.isPending || !puedeEnviar}
                onClick={() => guardar.mutate(true)}
                className="min-h-[48px] w-full rounded-md bg-status-warning px-4 py-3 text-base font-medium text-white disabled:opacity-50"
              >
                {guardar.isPending ? "Registrando…" : "Confirmar y registrar igual"}
              </button>
            </div>
          )}

          {soloLectura ? (
            <p className="rounded-md border border-border bg-surface-sunken p-3 text-sm text-ink-secondary">
              Tu usuario es de solo lectura y no puede registrar aplicaciones.
            </p>
          ) : !pendienteConfirmar ? (
            <button
              type="submit"
              disabled={!puedeEnviar || guardar.isPending}
              className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
            >
              {guardar.isPending ? "Registrando…" : "Registrar aplicación"}
            </button>
          ) : null}
        </form>
      )}
    </main>
  );
}
