"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useEffect, useId, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import {
  cargarReciboPdf,
  type ReciboCargado,
  crearLiquidacion,
  actualizarLiquidacion,
  fetchLiquidacion,
  subirRecibo,
  urlRecibo,
  type NuevaLiquidacionRequest,
} from "@/services/remuneracionesApi";
import { ApiError } from "@/services/apiClient";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { filterInputClass } from "@/components/ui/FilterBar";
import { Button, buttonClass } from "@/components/ui/Button";
import { MoneyInput } from "@/components/ui/MoneyInput";
import { useToast } from "@/components/ui/Toast";
import { formatMoneda } from "@/lib/format";
import { AdicionalSierra } from "@/components/remuneraciones/AdicionalSierra";

const HABERES: { campo: keyof NuevaLiquidacionRequest; label: string }[] = [
  { campo: "sueldoBasico", label: "Sueldo básico" },
  { campo: "antiguedad", label: "Antigüedad" },
  { campo: "adicFuturosAumentos", label: "Adic. futuros aumentos" },
  { campo: "diaGremio", label: "Día Gremio" },
  { campo: "aguinaldo", label: "Aguinaldo" },
  { campo: "vacaciones", label: "Vacaciones" },
  { campo: "ajuste", label: "Ajuste" },
  { campo: "ajusteNoRemunerativo", label: "Ajuste No Remunerativo" },
  { campo: "redondeo", label: "Redondeo" },
  { campo: "bonificacionAdicional", label: "Bonificación adicional" },
];

const DESCUENTOS: { campo: keyof NuevaLiquidacionRequest; label: string }[] = [
  { campo: "jubilacion", label: "Jubilación" },
  { campo: "ley19032", label: "Ley 19032" },
  { campo: "obraSocial", label: "Obra Social" },
  { campo: "obraSocialAcuerdos", label: "Obra Social Acuerdos" },
  { campo: "aporteSindical", label: "Aporte Sindical" },
  { campo: "servicioDeSepelio", label: "Servicio de Sepelio" },
];

const MESES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

function periodoSugerido(fechaISO: string): string {
  if (!fechaISO) return "";
  const [anio, mes] = fechaISO.split("-").map(Number);
  if (!anio || !mes) return "";
  return `${MESES[mes - 1]} ${anio}`;
}

type Conceptos = Record<string, number>;

const CONCEPTOS_VACIOS: Conceptos = Object.fromEntries(
  [...HABERES, ...DESCUENTOS].map((c) => [c.campo, 0])
);

function calcularNeto(conceptos: Conceptos): number {
  const haberes = HABERES.reduce((acc, c) => acc + (conceptos[c.campo] || 0), 0);
  const descuentos = DESCUENTOS.reduce((acc, c) => acc + (conceptos[c.campo] || 0), 0);
  return haberes - descuentos;
}

export function LiquidacionForm({
  idSalario,
  onGuardada,
  onCancelar,
  onEditar,
}: {
  idSalario?: number | null;
  onGuardada: () => Promise<void> | void;
  onCancelar?: () => void;
  /** Abre una liquidación ya cargada (desde un PDF) en modo edición. */
  onEditar?: (idSalario: number) => void;
}) {
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const formId = useId();
  const inputPdfRef = useRef<HTMLInputElement>(null);
  const inputAdjuntoRef = useRef<HTMLInputElement>(null);
  const [arrastrando, setArrastrando] = useState(false);
  const [leyendoPdf, setLeyendoPdf] = useState(false);
  const [errorPdf, setErrorPdf] = useState<string | null>(null);
  const [cargados, setCargados] = useState<ReciboCargado[]>([]);

  async function procesarPdf(file: File | undefined) {
    if (!file) return;
    setErrorPdf(null);
    setCargados([]);
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setErrorPdf("El archivo debe ser un PDF.");
      return;
    }
    setLeyendoPdf(true);
    try {
      const { recibos } = await cargarReciboPdf(file);
      await queryClient.invalidateQueries({ queryKey: ["remuneraciones"] });
      if (recibos.length === 1 && onEditar) {
        const r = recibos[0];
        showToast(
          r.yaEstaba
            ? `El recibo de ${r.empleado} (${r.periodo}) ya estaba cargado.`
            : `Se cargó el recibo de ${r.empleado}, período ${r.periodo}, neto ${formatMoneda(r.neto)}.`,
          "success"
        );
        onEditar(r.idSalario);
      } else {
        setCargados(recibos);
      }
    } catch (e) {
      setErrorPdf(e instanceof ApiError ? e.message : "No se pudo leer el recibo. Probá de nuevo.");
    } finally {
      setLeyendoPdf(false);
      if (inputPdfRef.current) inputPdfRef.current.value = "";
    }
  }

  const [empleado, setEmpleado] = useState<{ id: number | null; nombre: string | null }>({
    id: null,
    nombre: null,
  });
  const [fechaPago, setFechaPago] = useState("");
  const [periodoEditadoAMano, setPeriodoEditadoAMano] = useState(false);
  const [periodoLiquidado, setPeriodoLiquidado] = useState("");
  const [conceptos, setConceptos] = useState<Conceptos>(CONCEPTOS_VACIOS);
  const [archivo, setArchivo] = useState<File | null>(null);
  const [duplicadoAviso, setDuplicadoAviso] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Cargar datos si estamos en modo edición
  const { data: detalle, isLoading: cargandoDetalle } = useQuery({
    queryKey: ["liquidacion-detalle", idSalario],
    queryFn: () => fetchLiquidacion(idSalario!),
    enabled: !!idSalario,
  });

  useEffect(() => {
    if (detalle) {
      setEmpleado({ id: detalle.idContacto, nombre: detalle.empleado });
      setFechaPago(detalle.fechaPago || "");
      setPeriodoLiquidado(detalle.periodoLiquidado || "");
      setPeriodoEditadoAMano(true);
      const nuevosConceptos: Conceptos = {};
      const detalleRecord = detalle as unknown as Record<string, number | null | undefined>;
      [...HABERES, ...DESCUENTOS].forEach((c) => {
        nuevosConceptos[c.campo] = Number(detalleRecord[c.campo] ?? 0);
      });
      setConceptos(nuevosConceptos);
    }
  }, [detalle]);

  function actualizarFecha(valor: string) {
    setFechaPago(valor);
    if (!periodoEditadoAMano && !idSalario) {
      setPeriodoLiquidado(periodoSugerido(valor));
    }
  }

  function actualizarConcepto(campo: string, valor: number) {
    setConceptos((prev) => ({ ...prev, [campo]: valor }));
  }

  function abrirArchivoElegido(file: File) {
    const url = URL.createObjectURL(file);
    window.open(url, "_blank", "noopener,noreferrer");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  async function guardar(confirmarDuplicado: boolean) {
    if (!empleado.id) {
      setError("Elegí un empleado.");
      return;
    }
    if (!fechaPago) {
      setError("Ingresá la fecha de pago.");
      return;
    }
    if (!periodoLiquidado.trim()) {
      setError("Ingresá el período liquidado.");
      return;
    }

    setError(null);
    setGuardando(true);
    try {
      const request: NuevaLiquidacionRequest = {
        idContacto: empleado.id,
        fechaPago,
        periodoLiquidado: periodoLiquidado.trim(),
        confirmarDuplicado,
        ...conceptos,
      };

      let idFinal = idSalario;
      if (idSalario) {
        await actualizarLiquidacion(idSalario, request);
        showToast("Liquidación actualizada con éxito.", "success");
      } else {
        const resultado = await crearLiquidacion(request);
        idFinal = resultado.idSalario;
        showToast("Liquidación guardada.", "success");
      }

      setDuplicadoAviso(null);

      if (archivo && idFinal) {
        try {
          await subirRecibo(idFinal, archivo);
          showToast("Recibo subido.", "success");
        } catch (e) {
          showToast(
            e instanceof ApiError
              ? `Liquidación guardada, pero falló el recibo: ${e.message}`
              : "Liquidación guardada, pero falló la subida del recibo.",
            "danger"
          );
        }
      }

      await onGuardada();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setDuplicadoAviso(e.message);
      } else {
        setError(e instanceof ApiError ? e.message : "Error al guardar la liquidación.");
      }
    } finally {
      setGuardando(false);
    }
  }

  const neto = calcularNeto(conceptos);
  const totalHaberes = HABERES.reduce((a, c) => a + (conceptos[c.campo] || 0), 0);
  const totalDescuentos = DESCUENTOS.reduce((a, c) => a + (conceptos[c.campo] || 0), 0);
  const esSierra = empleado.id === 374;

  if (idSalario && cargandoDetalle) {
    return (
      <div
        className="rounded-lg border border-border bg-surface p-4 text-center text-sm text-ink-secondary"
        role="status"
      >
        Cargando datos de la liquidación…
      </div>
    );
  }

  function renderBloqueConceptos(
    titulo: string,
    ayuda: string,
    total: number,
    tipo: "haberes" | "descuentos",
    items: { campo: keyof NuevaLiquidacionRequest; label: string }[]
  ) {
    const esHaberes = tipo === "haberes";
    return (
      <section className="flex flex-col rounded-lg border border-border bg-surface-sunken/35 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/80 pb-3">
          <div className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`h-2.5 w-2.5 rounded-full ${
                esHaberes ? "bg-status-success" : "bg-status-danger/80"
              }`}
            />
            <div>
              <h3 className="text-sm font-semibold text-ink-primary">{titulo}</h3>
              <p className="text-[11px] text-ink-secondary">{ayuda}</p>
            </div>
          </div>
          <span
            className={`rounded-full px-2.5 py-1 text-xs font-semibold tabular-nums ${
              esHaberes
                ? "bg-status-success-bg text-status-success"
                : "bg-status-danger-bg text-status-danger"
            }`}
          >
            {formatMoneda(total)}
          </span>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-x-4 gap-y-3 sm:grid-cols-2">
          {items.map((c) => {
            const valor = conceptos[c.campo] || 0;
            return (
              <label key={c.campo} className="flex flex-col gap-1 text-xs font-medium text-ink-secondary">
                <span>{c.label}</span>
                <MoneyInput
                  className={`${filterInputClass} w-full bg-surface text-right tabular-nums transition-colors ${
                    valor === 0 ? "text-ink-muted" : "font-medium text-ink-primary"
                  }`}
                  moneda="Pesos"
                  value={valor}
                  onChange={(v) => actualizarConcepto(c.campo, v)}
                />
              </label>
            );
          })}
        </div>
      </section>
    );
  }

  const empleadoId = `${formId}-empleado`;
  const fechaPagoId = `${formId}-fecha-pago`;
  const periodoId = `${formId}-periodo`;

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-surface">
      {/* Cabecera */}
      <div className="flex items-start justify-between gap-4 border-b border-border bg-surface-sunken/40 px-5 py-4">
        <div>
          <h2 className="text-base font-semibold text-ink-primary">
            {idSalario
              ? `Editar liquidación${periodoLiquidado ? ` · ${periodoLiquidado}` : ""}`
              : "Nueva liquidación"}
          </h2>
          <p className="mt-0.5 text-xs text-ink-secondary">
            {idSalario
              ? "Revisá los conceptos, actualizá el recibo o registrá el adicional correspondiente."
              : "Subí el recibo en PDF para completar los campos automáticamente o cargá los datos a mano."}
          </p>
        </div>
        {onCancelar && (
          <button
            type="button"
            onClick={onCancelar}
            aria-label="Cerrar formulario"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-secondary transition-colors hover:bg-surface-sunken hover:text-ink-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-finance/40"
          >
            <svg className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
              <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
            </svg>
          </button>
        )}
      </div>

      {/* Cuerpo */}
      <div className="space-y-3 p-3">
        {/* Carga directa desde PDF (solo alta nueva) */}
        {!idSalario && (
          <section aria-label="Cargar recibo de sueldo desde PDF">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setArrastrando(true);
              }}
              onDragLeave={() => setArrastrando(false)}
              onDrop={(e) => {
                e.preventDefault();
                setArrastrando(false);
                void procesarPdf(e.dataTransfer.files?.[0]);
              }}
              className={`group flex flex-col items-center justify-center gap-2.5 rounded-lg border-2 border-dashed px-4 py-4 text-center transition-all ${
                arrastrando
                  ? "border-finance bg-finance-light/50"
                  : "border-border bg-surface-sunken/30 hover:border-finance/60 hover:bg-finance-light/20"
              }`}
            >
              <div className="flex h-11 w-11 items-center justify-center rounded-full bg-finance-light text-finance">
                <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} aria-hidden="true">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 16V4m0 0-4 4m4-4 4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
                </svg>
              </div>
              <div className="space-y-0.5">
                <p className="text-sm font-semibold text-ink-primary">Cargar recibo de sueldo (PDF)</p>
                <NotaLinea>{"Arrastrá el archivo acá o elegilo desde tu equipo. Se completa la liquidación sola y después la podés revisar."}</NotaLinea>
              </div>
              <Button
                variant="secondary"
                size="sm"
                disabled={leyendoPdf}
                onClick={() => inputPdfRef.current?.click()}
              >
                {leyendoPdf ? "Leyendo el recibo…" : "Elegir PDF"}
              </Button>
              <input
                ref={inputPdfRef}
                type="file"
                accept="application/pdf"
                aria-label="Elegir recibo de sueldo en PDF"
                className="sr-only"
                tabIndex={-1}
                onChange={(e) => void procesarPdf(e.target.files?.[0])}
              />
            </div>

            {errorPdf && (
              <p
                role="alert"
                className="mt-2.5 rounded-lg border border-status-danger/40 bg-status-danger-bg px-3.5 py-2 text-xs font-medium text-status-danger"
              >
                {errorPdf}
              </p>
            )}

            {cargados.length > 0 && (
              <ul className="mt-3 divide-y divide-border rounded-lg border border-border bg-surface text-sm">
                {cargados.map((r) => (
                  <li
                    key={r.idSalario}
                    className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5"
                  >
                    <span className="text-ink-primary">
                      {r.yaEstaba
                        ? `El recibo de ${r.empleado}, período ${r.periodo}, ya estaba cargado.`
                        : `Se cargó el recibo de ${r.empleado}, período ${r.periodo}, neto ${formatMoneda(r.neto)}.`}
                    </span>
                    {onEditar && (
                      <Button variant="secondary" size="sm" onClick={() => onEditar(r.idSalario)}>
                        Revisar / Editar
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {/* Datos de la liquidación */}
        <section>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">Datos de la liquidación</h3>
            {!idSalario && (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={inputAdjuntoRef}
                  type="file"
                  accept="application/pdf"
                  aria-label="Adjuntar recibo PDF opcional"
                  className="sr-only"
                  tabIndex={-1}
                  onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
                />
                {archivo ? (
                  <div className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface-sunken/60 px-2.5 py-1 text-xs">
                    <span className="max-w-[14rem] truncate font-medium text-ink-primary" title={archivo.name}>
                      {archivo.name}
                    </span>
                    <button
                      type="button"
                      className="font-medium text-finance hover:underline"
                      onClick={() => abrirArchivoElegido(archivo)}
                    >
                      Ver
                    </button>
                    <button
                      type="button"
                      className="text-ink-secondary hover:text-status-danger"
                      onClick={() => {
                        setArchivo(null);
                        if (inputAdjuntoRef.current) inputAdjuntoRef.current.value = "";
                      }}
                    >
                      Quitar
                    </button>
                  </div>
                ) : (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => inputAdjuntoRef.current?.click()}
                  >
                    Adjuntar PDF (opcional)
                  </Button>
                )}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="flex flex-col gap-1.5">
              {idSalario ? (
                <>
                  <label htmlFor={empleadoId} className="text-xs font-medium text-ink-secondary">
                    Empleado
                  </label>
                  <input
                    id={empleadoId}
                    className={`${filterInputClass} w-full bg-surface-sunken/60 text-ink-secondary`}
                    disabled
                    value={empleado.nombre ?? ""}
                  />
                </>
              ) : (
                <>
                  <span className="text-xs font-medium text-ink-secondary">Empleado</span>
                  <ContactoSelect
                    ariaLabel="Empleado"
                    tipoContacto="Empleado"
                    value={empleado.id}
                    razonSocial={empleado.nombre}
                    onChange={(id, nombre) => setEmpleado({ id, nombre })}
                    placeholder="Buscar empleado…"
                  />
                </>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor={fechaPagoId} className="text-xs font-medium text-ink-secondary">
                Fecha de pago
              </label>
              <input
                id={fechaPagoId}
                type="date"
                className={`${filterInputClass} w-full`}
                value={fechaPago}
                onChange={(e) => actualizarFecha(e.target.value)}
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor={periodoId} className="text-xs font-medium text-ink-secondary">
                Período liquidado
              </label>
              <input
                id={periodoId}
                className={`${filterInputClass} w-full`}
                value={periodoLiquidado}
                onChange={(e) => {
                  setPeriodoEditadoAMano(true);
                  setPeriodoLiquidado(e.target.value);
                }}
                placeholder="Ej: Octubre 2026"
              />
            </div>
          </div>
        </section>

        {/* Adicional de Marcelo Sierra (modo edición) */}
        {idSalario && esSierra && (
          <AdicionalSierra idSalario={idSalario} fechaSugerida={fechaPago} variante="tarjeta" />
        )}

        {/* Haberes y Descuentos */}
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          {renderBloqueConceptos(
            "Haberes",
            "Siempre en positivo, como en el recibo",
            totalHaberes,
            "haberes",
            HABERES
          )}
          {renderBloqueConceptos(
            "Descuentos",
            "En positivo: se restan automáticamente",
            totalDescuentos,
            "descuentos",
            DESCUENTOS
          )}
        </div>

        {/* Recibo (PDF) en modo edición */}
        {idSalario && (
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface-sunken/35 px-4 py-3.5">
            <div>
              <h3 className="text-sm font-semibold text-ink-primary">Recibo de sueldo (PDF)</h3>
              <p className="mt-0.5 text-xs text-ink-secondary">
                {archivo
                  ? `Nuevo archivo seleccionado: ${archivo.name}`
                  : "Podés abrir el recibo guardado en una ventana nueva o reemplazarlo por otro PDF."}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                ref={inputAdjuntoRef}
                type="file"
                accept="application/pdf"
                aria-label="Reemplazar recibo de sueldo en PDF"
                className="sr-only"
                tabIndex={-1}
                onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
              />
              <Button
                variant="secondary"
                size="sm"
                onClick={() => inputAdjuntoRef.current?.click()}
              >
                {archivo ? "Cambiar archivo" : "Reemplazar PDF"}
              </Button>
              {archivo && (
                <>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => abrirArchivoElegido(archivo)}
                  >
                    Ver archivo elegido
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setArchivo(null);
                      if (inputAdjuntoRef.current) inputAdjuntoRef.current.value = "";
                    }}
                  >
                    Quitar
                  </Button>
                </>
              )}
              <a
                href={urlRecibo(idSalario)}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonClass("secondary", "sm")}
              >
                <span>Ver recibo guardado</span>
                <svg className="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                  <path
                    fillRule="evenodd"
                    d="M4.25 5.5a.75.75 0 0 0-.75.75v8.5c0 .414.336.75.75.75h8.5a.75.75 0 0 0 .75-.75v-4a.75.75 0 0 1 1.5 0v4A2.25 2.25 0 0 1 12.75 17h-8.5A2.25 2.25 0 0 1 2 14.75v-8.5A2.25 2.25 0 0 1 4.25 4h5a.75.75 0 0 1 0 1.5h-5Zm7.25-.75a.75.75 0 0 1 .75-.75h3.5a.75.75 0 0 1 .75.75v3.5a.75.75 0 0 1-1.5 0V6.31l-5.47 5.47a.75.75 0 1 1-1.06-1.06l5.47-5.47H12.25a.75.75 0 0 1-.75-.75Z"
                    clipRule="evenodd"
                  />
                </svg>
              </a>
            </div>
          </section>
        )}

        {error && (
          <p
            role="alert"
            className="rounded-lg border border-status-danger/40 bg-status-danger-bg px-4 py-2.5 text-sm text-status-danger"
          >
            {error}
          </p>
        )}

        {duplicadoAviso && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-status-danger/40 bg-status-danger-bg px-4 py-3 text-sm text-status-danger"
          >
            <p>{duplicadoAviso}</p>
            <Button variant="danger" size="sm" disabled={guardando} onClick={() => guardar(true)}>
              Guardar de todos modos
            </Button>
          </div>
        )}
      </div>

      {/* Pie / Resumen de Neto integrado */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border bg-surface-sunken/50 px-5 py-4">
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
          <div>
            <div className="text-[11px] font-medium uppercase tracking-wide text-ink-secondary">
              Neto a cobrar
            </div>
            <div className="text-lg font-semibold font-data text-ink-primary">{formatMoneda(neto)}</div>
          </div>
          <div className="flex items-center gap-3 text-xs text-ink-secondary">
            <span>
              Haberes <strong className="font-semibold tabular-nums text-status-success">{formatMoneda(totalHaberes)}</strong>
            </span>
            <span aria-hidden="true">−</span>
            <span>
              Descuentos <strong className="font-semibold tabular-nums text-status-danger">{formatMoneda(totalDescuentos)}</strong>
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          {onCancelar && (
            <Button variant="secondary" disabled={guardando} onClick={onCancelar}>
              Cancelar
            </Button>
          )}
          <Button variant="primary" disabled={guardando} onClick={() => guardar(false)}>
            {guardando ? "Guardando…" : idSalario ? "Guardar cambios" : "Guardar liquidación"}
          </Button>
        </div>
      </div>
    </div>
  );
}

// Mantener compatibilidad retroactiva con imports de NuevaLiquidacionForm
export const NuevaLiquidacionForm = LiquidacionForm;
