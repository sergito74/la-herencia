"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { NumberInput } from "@/components/ui/NumberInput";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  fetchCategoriasHacienda,
  fetchEstablecimientos,
  fetchStock,
  registrarRecuento,
} from "@/services/ganaderiaApi";

function hoyIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

type Clave = string; // `p:${idCategoria}` | `t:${idDueno}:${idCategoria}`

interface FilaConteo {
  clave: Clave;
  idCategoria: number;
  nombre: string;
  idDueno: number | null;
  duenoNombre: string;
}

interface GrupoTercero {
  idDueno: number;
  duenoNombre: string;
  filas: FilaConteo[];
}

const claveFila = (idDueno: number | null, idCategoria: number): Clave =>
  idDueno == null ? `p:${idCategoria}` : `t:${idDueno}:${idCategoria}`;

/** 052 US2 / FR-017 / T083 (TEC-028): recuento de hacienda en el campo (apto celular 360 px, una columna).
 * Conserva la referencia real de dueño (`idDueno`) por cada fila de terceros, sin agrupar dueños distintos ni asumir un contacto fijo. */
export default function RecuentoPage() {
  const { usuario } = useAuth();
  const soloLectura = usuario?.rol === "Lectura";
  const esCampo = usuario?.rol === "Campo";
  const qc = useQueryClient();

  const [fecha, setFecha] = useState(hoyIso);
  const [establecimientoSel, setEstablecimientoSel] = useState<number | null>(null);
  const [conteo, setConteo] = useState<Record<Clave, number | null>>({});
  const [obs, setObs] = useState("");
  const [resultado, setResultado] = useState<{
    mensaje: string;
    diferencias: { categoria: string; dueno: number | null; diferencia: number }[];
  } | null>(null);

  const estsQ = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos });
  const catsQ = useQuery({ queryKey: ["ganaderia", "categorias"], queryFn: fetchCategoriasHacienda });
  const establecimientos = estsQ.data?.items ?? [];
  const establecimiento = establecimientoSel ?? establecimientos[0]?.id ?? null;

  const esperadoQ = useQuery({
    queryKey: ["ganaderia", "stock", fecha, establecimiento, "todos"],
    queryFn: () => fetchStock(fecha, establecimiento!),
    enabled: establecimiento != null,
  });

  useEffect(() => {
    setConteo({});
    setObs("");
    setResultado(null);
  }, [fecha, establecimiento]);

  const { esp, filasPropias, gruposTerceros, nombresPorIdDueno, tercerosSinReferencia } = useMemo(() => {
    const mapa: Record<Clave, number> = {};
    const nombresDueno = new Map<number, string>();
    const catsPorId = new Map<number, { nombre: string; orden: number }>();
    const itemsCat = catsQ.data?.items ?? [];
    itemsCat.forEach((c, idx) => catsPorId.set(c.id, { nombre: c.nombre, orden: idx }));

    const tercerosPorDueno = new Map<number, { duenoNombre: string; categorias: Map<number, string> }>();
    let sinRef = 0;

    for (const c of esperadoQ.data?.categorias ?? []) {
      if (c.dueno === "Propia") {
        const clave = claveFila(null, c.idCategoria);
        mapa[clave] = (mapa[clave] ?? 0) + c.cabezas;
        continue;
      }
      if (c.idDueno == null) {
        sinRef += 1;
        continue;
      }
      const idDueno = c.idDueno;
      const duenoNombre = c.duenoNombre?.trim() || "De terceros";
      nombresDueno.set(idDueno, duenoNombre);
      const clave = claveFila(idDueno, c.idCategoria);
      mapa[clave] = (mapa[clave] ?? 0) + c.cabezas;
      let grupo = tercerosPorDueno.get(idDueno);
      if (!grupo) {
        grupo = { duenoNombre, categorias: new Map<number, string>() };
        tercerosPorDueno.set(idDueno, grupo);
      }
      if (!grupo.categorias.has(c.idCategoria)) {
        grupo.categorias.set(c.idCategoria, catsPorId.get(c.idCategoria)?.nombre ?? c.categoria ?? "Categoría");
      }
    }

    const propias: FilaConteo[] = itemsCat.map((c) => ({
      clave: claveFila(null, c.id),
      idCategoria: c.id,
      nombre: c.nombre,
      idDueno: null,
      duenoNombre: "Propia",
    }));

    const grupos: GrupoTercero[] = [];
    for (const [idDueno, info] of tercerosPorDueno.entries()) {
      const filas: FilaConteo[] = [...info.categorias.entries()]
        .sort((a, b) => (catsPorId.get(a[0])?.orden ?? 9999) - (catsPorId.get(b[0])?.orden ?? 9999))
        .map(([idCategoria, nombre]) => ({
          clave: claveFila(idDueno, idCategoria),
          idCategoria,
          nombre,
          idDueno,
          duenoNombre: info.duenoNombre,
        }));
      grupos.push({ idDueno, duenoNombre: info.duenoNombre, filas });
    }

    return {
      esp: mapa,
      filasPropias: propias,
      gruposTerceros: grupos,
      nombresPorIdDueno: nombresDueno,
      tercerosSinReferencia: sinRef,
    };
  }, [catsQ.data, esperadoQ.data]);

  const todasLasFilas = useMemo(
    () => [...filasPropias, ...gruposTerceros.flatMap((g) => g.filas)],
    [filasPropias, gruposTerceros],
  );
  const contado = (k: Clave) => conteo[k] ?? esp[k] ?? 0;

  const { totalEsperado, totalContado, cantDiferencias } = useMemo(() => {
    let tEsp = 0;
    let tCont = 0;
    let difs = 0;
    for (const f of todasLasFilas) {
      const e = esp[f.clave] ?? 0;
      const c = conteo[f.clave] ?? e;
      tEsp += e;
      tCont += c;
      if (c !== e) difs += 1;
    }
    return { totalEsperado: tEsp, totalContado: tCont, cantDiferencias: difs };
  }, [todasLasFilas, esp, conteo]);

  const hayDiferencia = cantDiferencias > 0;
  const difTotal = totalContado - totalEsperado;

  const guardar = useMutation({
    mutationFn: () =>
      registrarRecuento({
        fecha,
        establecimiento: establecimiento!,
        origen: "Recuento",
        observaciones: obs.trim() || null,
        detalle: todasLasFilas
          .filter((f) => contado(f.clave) > 0)
          .map((f) => ({
            categoria: f.idCategoria,
            dueno: f.idDueno,
            cabezas: contado(f.clave),
          })),
      }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["ganaderia"] });
      setResultado({
        mensaje: r.diferencias.length
          ? "Recuento guardado con diferencias respecto a lo esperado."
          : "Recuento guardado: coincide con lo esperado.",
        diferencias: r.diferencias,
      });
    },
  });

  const cargarOtro = () => {
    setConteo({});
    setObs("");
    setResultado(null);
    esperadoQ.refetch();
  };

  const renderGrupo = (key: string, titulo: string, filas: FilaConteo[]) => (
    <section key={key} className="space-y-2 rounded-lg border border-border bg-surface p-3">
      <h2 className="text-sm font-semibold text-ink-primary break-words">{titulo}</h2>
      <ul className="divide-y divide-border">
        {filas.map((f) => {
          const e = esp[f.clave] ?? 0;
          const actual = contado(f.clave);
          const dif = actual - e;
          return (
            <li key={f.clave} className="flex items-center justify-between gap-3 py-2.5 first:pt-1 last:pb-1">
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium text-ink-primary break-words">{f.nombre}</div>
                <div className="mt-0.5 text-xs text-ink-secondary">
                  Esperado <span className="font-data">{formatNumero(e)}</span>
                  {dif !== 0 && (
                    <span className={`font-data font-medium ${dif < 0 ? "text-status-danger" : "text-status-warning"}`}>
                      {" "}
                      · {dif > 0 ? "+" : ""}
                      {formatNumero(dif)}
                    </span>
                  )}
                </div>
              </div>
              <NumberInput
                value={actual}
                onChange={(v) => {
                  setConteo((prev) => ({ ...prev, [f.clave]: v == null ? 0 : Math.max(0, Math.trunc(v)) }));
                  setResultado(null);
                }}
                maxDecimales={0}
                disabled={soloLectura}
                className="min-h-[44px] w-24 shrink-0 rounded-md border border-border bg-surface px-2.5 py-2 text-right font-data text-base text-ink-primary"
              />
            </li>
          );
        })}
      </ul>
    </section>
  );

  const cargando = estsQ.isLoading || catsQ.isLoading || (establecimiento != null && esperadoQ.isLoading);
  const hayError = estsQ.isError || catsQ.isError || esperadoQ.isError;

  return (
    <main className="mx-auto w-full max-w-lg px-3 py-3 sm:px-4">
      <PageHeader titulo="Recuento de hacienda" volver={esCampo ? undefined : "/ganaderia/stock"} />

      {cargando ? (
        <LoadingState rows={8} />
      ) : hayError ? (
        <ErrorState
          message="No se pudo cargar la existencia esperada para el recuento."
          onRetry={() => {
            estsQ.refetch();
            catsQ.refetch();
            esperadoQ.refetch();
          }}
        />
      ) : resultado ? (
        <section className="space-y-3 rounded-lg border border-status-success bg-status-success-bg p-4">
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-status-success">Recuento guardado</h2>
            <p className="text-sm text-ink-primary">{resultado.mensaje}</p>
            {resultado.diferencias.length > 0 && (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-primary">
                {resultado.diferencias.map((d, idx) => (
                  <li key={`${d.categoria}-${d.dueno ?? "p"}-${idx}`}>
                    {d.categoria}
                    {d.dueno != null ? ` (${nombresPorIdDueno.get(d.dueno) ?? "de terceros"})` : ""}:{" "}
                    <span className="font-data font-medium">
                      {d.diferencia > 0 ? "+" : ""}
                      {formatNumero(d.diferencia)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={cargarOtro}
              className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
            >
              Cargar otro recuento
            </button>
            {!esCampo && (
              <Link
                href="/ganaderia/stock"
                className="flex min-h-[44px] w-full items-center justify-center rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-ink-primary"
              >
                Volver a Stock de hacienda
              </Link>
            )}
          </div>
        </section>
      ) : (
        <div className="space-y-3">
          {/* Fecha y campo */}
          <section className="space-y-3 rounded-lg border border-border bg-surface p-3">
            <label className="block text-sm font-medium text-ink-primary">
              Fecha del recuento
              <input
                type="date"
                value={fecha}
                onChange={(e) => setFecha(e.target.value || hoyIso())}
                className="mt-1 block min-h-[44px] w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
              />
            </label>

            <div>
              <span className="block text-sm font-medium text-ink-primary">Establecimiento</span>
              {establecimientos.length <= 4 ? (
                <div className="mt-1 grid grid-cols-2 gap-2" role="radiogroup" aria-label="Establecimiento">
                  {establecimientos.map((est) => {
                    const activo = establecimiento === est.id;
                    return (
                      <button
                        key={est.id}
                        type="button"
                        role="radio"
                        aria-checked={activo}
                        onClick={() => setEstablecimientoSel(est.id)}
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
                  onChange={(e) => setEstablecimientoSel(e.target.value ? Number(e.target.value) : null)}
                  className="mt-1 min-h-[44px] w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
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

          {/* Resumen */}
          <section className="grid grid-cols-3 gap-2 rounded-lg border border-border bg-surface-sunken/60 p-3 text-center">
            <div className="min-w-0">
              <div className="text-[11px] uppercase tracking-wide text-ink-muted">Esperado</div>
              <div className="font-data text-base font-semibold text-ink-primary">{formatNumero(totalEsperado)}</div>
            </div>
            <div className="min-w-0">
              <div className="text-[11px] uppercase tracking-wide text-ink-muted">Contado</div>
              <div className="font-data text-base font-semibold text-ink-primary">{formatNumero(totalContado)}</div>
            </div>
            <div className="min-w-0">
              <div className="text-[11px] uppercase tracking-wide text-ink-muted">Diferencia</div>
              <div
                className={`font-data text-base font-semibold ${
                  difTotal === 0
                    ? "text-status-success"
                    : difTotal < 0
                      ? "text-status-danger"
                      : "text-status-warning"
                }`}
              >
                {difTotal > 0 ? "+" : ""}
                {formatNumero(difTotal)}
              </div>
            </div>
          </section>

          {renderGrupo("propia", "Hacienda propia", filasPropias)}
          {gruposTerceros.map((g) =>
            renderGrupo(`tercero-${g.idDueno}`, `Hacienda de terceros · ${g.duenoNombre}`, g.filas),
          )}

          {tercerosSinReferencia > 0 && (
            <p className="rounded-md border border-status-warning bg-status-warning-bg p-3 text-xs text-ink-primary">
              Hay hacienda de terceros sin dueño identificado en el stock; revisala desde administración antes de
              guardarla en el recuento.
            </p>
          )}

          {hayDiferencia && (
            <section className="rounded-lg border border-status-warning bg-status-warning-bg p-3">
              <label className="block text-sm font-medium text-ink-primary">
                Motivo de la diferencia (obligatorio)
                <textarea
                  value={obs}
                  onChange={(e) => setObs(e.target.value)}
                  rows={2}
                  maxLength={300}
                  placeholder="Explicá por qué difiere el conteo…"
                  className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
                />
              </label>
            </section>
          )}

          {!hayDiferencia && (
            <section className="rounded-lg border border-border bg-surface p-3">
              <label className="block text-sm font-medium text-ink-primary">
                Observaciones (opcional)
                <textarea
                  value={obs}
                  onChange={(e) => setObs(e.target.value)}
                  rows={2}
                  maxLength={300}
                  className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-base"
                />
              </label>
            </section>
          )}

          {guardar.isError && (
            <div className="rounded-md border border-status-danger bg-status-danger-bg p-3 text-sm text-status-danger break-words">
              {guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar el recuento."}
            </div>
          )}

          {soloLectura ? (
            <p className="rounded-md border border-border bg-surface-sunken p-3 text-sm text-ink-secondary">
              Tu usuario es de solo lectura y no puede guardar recuentos.
            </p>
          ) : (
            <button
              type="button"
              disabled={guardar.isPending || establecimiento == null || (hayDiferencia && !obs.trim())}
              onClick={() => guardar.mutate()}
              className="min-h-[48px] w-full rounded-md bg-accion px-4 py-3 text-base font-medium text-white hover:bg-accion-hover disabled:opacity-50"
            >
              {guardar.isPending ? "Guardando…" : "Guardar recuento"}
            </button>
          )}
        </div>
      )}
    </main>
  );
}
