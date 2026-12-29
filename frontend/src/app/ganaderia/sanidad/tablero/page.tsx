"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { BadgeEstado } from "@/components/ganaderia/agenda/BadgeEstado";
import { PageHeader } from "@/components/ui/PageHeader";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha } from "@/lib/format";
import {
  desuscribirPushSanidad, fetchEstablecimientos, fetchJornadaSanidad, fetchPushConfigSanidad,
  fetchTableroSanidad, fetchTareaAgenda, generarPedidoManualSanidad, suscribirPushSanidad,
  type AvisoTablero, type BurbujaTablero, type CertezaJornada, type EstadoJornada,
  type ModoTablero, type PedidoManualRespuesta, type PresupuestoJornada, type ResumenAnualPresupuesto,
} from "@/services/ganaderiaApi";

const MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"] as const;
const MESES_GANADERO = ["Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic", "Ene", "Feb", "Mar"] as const;
const inputCls = "h-8 rounded-md border border-border bg-surface px-2 text-sm";

/** Certeza con texto + símbolo + color (no solo color): tentativo ○, oficial ◆, confirmado ●. */
const CERTEZA: Record<CertezaJornada, { simbolo: string; etiqueta: string; clase: string }> = {
  tentativo: { simbolo: "○", etiqueta: "Tentativo", clase: "border-border bg-surface-sunken text-ink-secondary" },
  oficial: { simbolo: "◆", etiqueta: "Oficial", clase: "border-finance bg-surface text-finance" },
  confirmado: { simbolo: "●", etiqueta: "Confirmado", clase: "border-status-success bg-status-success-bg text-status-success" },
};

const anioActual = () => new Date().getFullYear();
const b64UrlABytes = (b64: string) => {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const bin = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out;
};
const bytesAB64Url = (buf: ArrayBuffer | null) => {
  if (!buf) return "";
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
};
const cabezasTexto = (c: number | null | undefined) => (c ? `${c} cab.` : "");
const etiquetaActividad = (a: string) => (a === "RevisiónToros" ? "Revisación de toros" : a);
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
const claveBurbuja = (b: BurbujaTablero) => (b.idJornada ? `j-${b.idJornada}` : `t-${b.idTarea}`);
const formatoImporte = (monto: number | null | undefined, moneda: string) => {
  if (monto == null) return "Pendiente";
  const prefijo = moneda === "USD" ? "US$ " : "$ ";
  return `${prefijo}${monto.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

const ESTADO_JORNADA_ETIQUETA: Record<EstadoJornada, string> = {
  planificada: "Planificada",
  preparada: "Preparada",
  ejecutada_parcial: "Ejecutada parcial",
  ejecutada: "Ejecutada",
  cerrada_con_acta: "Cerrada con acta",
};

/** Tablero anual de Sanidad 2027 (Corte 1, solo lectura): panorama Ahora/Próximo/Atrasado y banda anual por
 * actividad sobre la agenda del 053. El detalle y el registro de lo hecho se hacen con las acciones de la agenda. */
export default function TableroSanidadPage() {
  const { usuario } = useAuth();
  const rol = usuario?.rol;
  // «Registrar lo hecho» reutiliza las acciones del 053 (agenda): solo los roles operativos las tienen.
  const puedeRegistrar = rol === "Administrador" || rol === "Campo";
  // FR-T10 / PA-08: generar pedido manual está reservado exclusivamente a Sergio (Administrador).
  const puedePedir = rol === "Administrador";
  const puedeAvisosCelular = rol === "Administrador" || rol === "Campo" || rol === "Veterinario";

  const [ejercicio, setEjercicio] = useState(() => Math.max(2027, anioActual()));
  const [modo, setModo] = useState<ModoTablero>("calendario");
  const [alcance, setAlcance] = useState<"" | "propia" | "terceros">("");
  const [detalle, setDetalle] = useState<BurbujaTablero | null>(null);
  const [pedidoBorrador, setPedidoBorrador] = useState<PedidoManualRespuesta | null>(null);
  const [errorPedido, setErrorPedido] = useState<string | null>(null);
  const [mensajeAvisos, setMensajeAvisos] = useState<string | null>(null);
  const [cambiandoAvisos, setCambiandoAvisos] = useState(false);
  const [establecimiento, setEstablecimiento] = useState<number>();

  const pushQ = useQuery({
    queryKey: ["sanidad-push-config"],
    queryFn: fetchPushConfigSanidad,
    enabled: puedeAvisosCelular,
  });

  const activarAvisosCelular = async () => {
    if (!pushQ.data?.disponible || !pushQ.data.publicKey) return;
    if (typeof window === "undefined" || !("serviceWorker" in navigator) || !("PushManager" in window)) {
      setMensajeAvisos("Este navegador no admite avisos en el celular.");
      return;
    }
    setCambiandoAvisos(true);
    setMensajeAvisos(null);
    try {
      const permiso = await Notification.requestPermission();
      if (permiso !== "granted") {
        setMensajeAvisos("No se autorizó recibir avisos en este dispositivo.");
        return;
      }
      const reg = await navigator.serviceWorker.register("/sw-sanidad-push.js");
      await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription())
        ?? (await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: b64UrlABytes(pushQ.data.publicKey),
        }));
      await suscribirPushSanidad({
        endpoint: sub.endpoint,
        p256dh: bytesAB64Url(sub.getKey("p256dh")),
        auth: bytesAB64Url(sub.getKey("auth")),
        dispositivoLabel: /android|iphone|ipad/i.test(navigator.userAgent) ? "Celular" : "Navegador",
      });
      setMensajeAvisos("Avisos activados en este dispositivo.");
      await pushQ.refetch();
    } catch {
      setMensajeAvisos("No se pudieron activar los avisos en este momento.");
    } finally {
      setCambiandoAvisos(false);
    }
  };

  const desactivarAvisosCelular = async () => {
    setCambiandoAvisos(true);
    setMensajeAvisos(null);
    try {
      let endpoint: string | undefined;
      if (typeof window !== "undefined" && "serviceWorker" in navigator) {
        const reg = await navigator.serviceWorker.getRegistration("/sw-sanidad-push.js");
        const sub = await reg?.pushManager.getSubscription();
        if (sub) {
          endpoint = sub.endpoint;
          await sub.unsubscribe();
        }
      }
      await desuscribirPushSanidad(endpoint);
      setMensajeAvisos("Avisos desactivados en este dispositivo.");
      await pushQ.refetch();
    } catch {
      setMensajeAvisos("No se pudieron desactivar los avisos en este momento.");
    } finally {
      setCambiandoAvisos(false);
    }
  };

  const pedidoMut = useMutation({
    mutationFn: generarPedidoManualSanidad,
    onSuccess: (res) => {
      setErrorPedido(null);
      setPedidoBorrador(res);
    },
    onError: (err: unknown) => {
      setErrorPedido(err instanceof Error ? err.message : "No se pudo armar el pedido manual.");
    },
  });

  const pedirDesdeAviso = (a: AvisoTablero) => {
    if (!puedePedir) return;
    pedidoMut.mutate({
      idJornada: a.idJornada ?? undefined,
      idTarea: a.idTarea ?? undefined,
      ejercicio,
      items: a.concepto && a.faltante ? [{
        concepto: a.concepto,
        cantidad: a.faltante,
        unidad: a.unidad ?? undefined,
        idProducto: a.idProducto ?? undefined,
      }] : undefined,
    });
  };
  const establecimientos = useQuery({ queryKey: ["ganaderia", "establecimientos"], queryFn: fetchEstablecimientos });
  const idEstablecimiento = establecimiento ?? establecimientos.data?.items.find(
    (item) => item.nombre.trim().toLowerCase() === "la herencia",
  )?.id;

  const q = useQuery({
    queryKey: ["tablero-sanidad", ejercicio, modo, alcance, idEstablecimiento],
    queryFn: () => fetchTableroSanidad(ejercicio, modo, alcance || undefined, idEstablecimiento || undefined),
    enabled: !establecimientos.isPending,
  });

  const meses = modo === "ganadero" ? MESES_GANADERO : MESES;
  const subtitulo = modo === "ganadero" ? `Ejercicio ganadero ${ejercicio}/${String(ejercicio + 1).slice(-2)}` : `Año ${ejercicio}`;

  return (
    <div className="space-y-3">
      <PageHeader
        titulo={<span>Tablero de Sanidad <span className="text-sm font-normal text-ink-secondary">· {subtitulo}</span></span>}
      >
        <div className="flex flex-wrap items-center gap-2">
          <select className={inputCls} value={ejercicio} onChange={(e) => setEjercicio(Number(e.target.value))} aria-label="Año">
            {[anioActual() - 1, anioActual(), 2027, 2028].filter((v, i, a) => a.indexOf(v) === i).sort()
              .map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
          <select className={inputCls} value={modo} onChange={(e) => setModo(e.target.value as ModoTablero)} aria-label="Eje">
            <option value="calendario">Año calendario</option>
            <option value="ganadero">Ejercicio ganadero</option>
          </select>
          <select className={inputCls} value={alcance} onChange={(e) => setAlcance(e.target.value as "" | "propia" | "terceros")} aria-label="Hacienda">
            <option value="">Propia y terceros</option>
            <option value="propia">Solo propia</option>
            <option value="terceros">Solo terceros</option>
          </select>
          <select className={inputCls} value={idEstablecimiento ?? 0}
            onChange={(e) => setEstablecimiento(Number(e.target.value))} aria-label="Establecimiento">
            <option value={0}>Todos los establecimientos</option>
            {establecimientos.data?.items.map((item) => <option key={item.id} value={item.id}>{item.nombre}</option>)}
          </select>
          {puedeAvisosCelular && pushQ.data && (
            pushQ.data.disponible ? (
              <button
                type="button"
                disabled={cambiandoAvisos}
                onClick={pushQ.data.suscripto ? desactivarAvisosCelular : activarAvisosCelular}
                className="inline-flex h-7 items-center rounded-md px-2.5 text-xs border border-border bg-surface font-medium text-ink-primary disabled:opacity-50"
              >
                {cambiandoAvisos
                  ? "Actualizando…"
                  : pushQ.data.suscripto
                    ? "Avisos en celular: Activos"
                    : "Activar avisos en este celular"}
              </button>
            ) : (
              <span className="text-xs text-ink-secondary">Avisos al celular: Próximamente</span>
            )
          )}
        </div>
      </PageHeader>
      {mensajeAvisos && (
        <div className="rounded-md border border-border bg-surface-sunken px-3 py-1.5 text-xs text-ink-secondary">
          {mensajeAvisos}
        </div>
      )}

      {q.isError ? <ErrorState message="No se pudo cargar el tablero." onRetry={() => q.refetch()} />
        : q.isPending || !q.data ? <LoadingState />
        : (() => {
          const d = q.data;
          return (
            <div className="space-y-3">
              {d.avisos.length > 0 && (
                <ul className="space-y-2">
                  {d.avisos.map((a, i) => (
                    <li key={i} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-status-warning bg-status-warning-bg p-2 text-sm">
                      <div className="space-y-0.5">
                        <div>⚠ {a.texto}</div>
                        {a.etiquetaCelular && (
                          <div className="text-xs text-ink-secondary">
                            {a.destinatario ? `Para ${a.destinatario} · ` : ""}{a.etiquetaCelular}
                          </div>
                        )}
                      </div>
                      {a.tipo === "faltante-insumo" && puedePedir && (
                        <button
                          type="button"
                          disabled={pedidoMut.isPending}
                          onClick={() => pedirDesdeAviso(a)}
                          className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-7 px-2.5 text-xs"
                        >
                          {pedidoMut.isPending ? "Armando…" : "Generar pedido"}
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}

              {errorPedido && (
                <div className="rounded-md border border-status-danger bg-surface p-2 text-xs text-status-danger">
                  {errorPedido}
                </div>
              )}

              {pedidoBorrador && (
                <section className="rounded-md border border-finance bg-surface p-3 text-sm space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-semibold">Pedido manual preparado</h3>
                    <button
                      type="button"
                      onClick={() => setPedidoBorrador(null)}
                      className="text-xs text-ink-secondary underline"
                    >
                      Cerrar
                    </button>
                  </div>
                  <NotaLinea>{"Borrador manual para gestionar la compra. No crea compras automáticas ni envía comunicaciones."}</NotaLinea>
                  <ul className="list-disc pl-4 text-xs space-y-0.5">
                    {pedidoBorrador.items.map((it, idx) => (
                      <li key={idx}>
                        {it.concepto}: {it.cantidad}{it.unidad ? ` ${it.unidad}` : ""}
                        {it.subtotalEstimado != null && it.moneda
                          ? ` · Estimado ${formatoImporte(it.subtotalEstimado, it.moneda)}`
                          : " · Precio de referencia pendiente"}
                      </li>
                    ))}
                  </ul>
                  {Object.keys(pedidoBorrador.totalesEstimadosPorMoneda).length > 0 && (
                    <p className="text-xs font-medium">
                      Total estimado:{" "}
                      {Object.entries(pedidoBorrador.totalesEstimadosPorMoneda)
                        .map(([m, v]) => formatoImporte(v, m))
                        .join(" · ")}
                    </p>
                  )}
                </section>
              )}

              {/* Panorama primero (en móvil se apila; es lo primero que se ve). */}
              <section className="grid gap-3 sm:grid-cols-3">
                <ColumnaPanorama titulo="Ahora" pista="Hoy y los próximos 10 días" items={d.panorama.ahora} onAbrir={setDetalle} tono="now" />
                <ColumnaPanorama titulo="Próximo" pista="Dentro de 11 a 28 días" items={d.panorama.proximo} onAbrir={setDetalle} tono="next" />
                <ColumnaPanorama titulo="Atrasado" pista="Vencidas sin cerrar" items={d.panorama.atrasado} onAbrir={setDetalle} tono="late" />
              </section>

              {/* Banda anual por actividad (una fila por actividad × 12 meses). */}
              <section className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold">Banda anual por actividad</h2>
                  <Leyenda />
                </div>
                {d.banda.length === 0 ? (
                  <EmptyState message="No hay actividades fechadas en este período." detalle="Cambiá de año o de eje, o revisá «Por ubicar»." />
                ) : (
                  <div className="overflow-x-auto rounded-md border border-border">
                    <table className="w-full min-w-[640px] border-collapse text-sm">
                      <thead>
                        <tr className="bg-surface-sunken text-xs text-ink-secondary">
                          <th className="sticky left-0 z-10 bg-surface-sunken px-2 py-1.5 text-left font-medium">Actividad</th>
                          {meses.map((m) => <th key={m} className="p-1 text-center font-medium">{m}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {d.banda.map((fila) => (
                          <tr key={fila.actividad} className="border-t border-border">
                            <th className="sticky left-0 z-10 bg-surface px-2 py-1.5 text-left font-medium">{etiquetaActividad(fila.actividad)}</th>
                            {fila.meses.map((mes) => (
                              <td key={mes.mes} className="p-1 text-center align-middle">
                                <div className="flex flex-wrap justify-center gap-1">
                                  {mes.jornadas.map((b) => <Burbuja key={claveBurbuja(b)} b={b} onAbrir={setDetalle} />)}
                                </div>
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              {d.porUbicar.length > 0 && (
                <section className="space-y-2">
                  <h2 className="text-base font-semibold">Por ubicar <span className="text-sm font-normal text-ink-secondary">· sin fecha programada</span></h2>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {d.porUbicar.map((b) => <Tarjeta key={claveBurbuja(b)} b={b} onAbrir={setDetalle} />)}
                  </div>
                </section>
              )}

              {d.presupuesto && (
                <ResumenPresupuestoAnual resumen={d.presupuesto.resumenAnual} />
              )}
            </div>
          );
        })()}

      {detalle && (
        <DetalleDrawer
          burbuja={detalle}
          puedeRegistrar={puedeRegistrar}
          puedePedir={puedePedir}
          presupuestoJornada={
            q.data?.presupuesto?.jornadas.find((pj) =>
              detalle.idJornada != null
                ? pj.idJornada === detalle.idJornada
                : pj.idJornada == null && pj.idTarea === detalle.idTarea
            ) ?? null
          }
          onGenerarPedido={(pj) => {
            if (!puedePedir) return;
            pedidoMut.mutate({
              idJornada: pj.idJornada ?? undefined,
              idTarea: pj.idTarea ?? undefined,
              ejercicio,
              items: pj.faltantes.map((f) => ({
                concepto: f.concepto,
                cantidad: f.faltante,
                unidad: f.unidad ?? undefined,
                idProducto: f.idProducto ?? undefined,
              })),
            });
          }}
          pidiendo={pedidoMut.isPending}
          onCerrar={() => setDetalle(null)}
        />
      )}
    </div>
  );
}

function Leyenda() {
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-ink-secondary">
      {(Object.keys(CERTEZA) as CertezaJornada[]).map((c) => (
        <span key={c} className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 ${CERTEZA[c].clase}`}>
          {CERTEZA[c].simbolo} {CERTEZA[c].etiqueta}
        </span>
      ))}
    </div>
  );
}

const TONOS = {
  now: "border-finance",
  next: "border-border",
  late: "border-status-danger",
} as const;

function ColumnaPanorama({ titulo, pista, items, onAbrir, tono }: {
  titulo: string; pista: string; items: BurbujaTablero[]; onAbrir: (b: BurbujaTablero) => void;
  tono: keyof typeof TONOS;
}) {
  const visibles = items.slice(0, 4);
  return (
    <div className={`space-y-2 rounded-md border-l-4 bg-surface p-2 ${TONOS[tono]}`}>
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold">{titulo} <span className="text-ink-secondary">({items.length})</span></h3>
      </div>
      <p className="text-xs text-ink-secondary">{pista}</p>
      {items.length === 0 ? <p className="text-xs text-ink-muted">Nada por ahora.</p>
        : visibles.map((b) => <Tarjeta key={claveBurbuja(b)} b={b} onAbrir={onAbrir} />)}
      {items.length > visibles.length && (
        <p className="text-xs text-ink-secondary">y {items.length - visibles.length} más…</p>
      )}
    </div>
  );
}

function Tarjeta({ b, onAbrir }: { b: BurbujaTablero; onAbrir: (b: BurbujaTablero) => void }) {
  const act = etiquetaActividad(b.actividad);
  return (
    <button type="button" onClick={() => onAbrir(b)}
      className="block w-full rounded-md border border-border bg-surface p-2 text-left text-sm hover:border-finance">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium">{act}</span>
        <span className={`rounded-full border px-1.5 text-xs ${CERTEZA[b.certeza].clase}`} title={CERTEZA[b.certeza].etiqueta}>
          {CERTEZA[b.certeza].simbolo}
        </span>
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-secondary">
        {b.fechaProgramada && <span>{formatFecha(b.fechaProgramada)}</span>}
        {b.cabezas != null && <span>· {cabezasTexto(b.cabezas)}</span>}
        <span>· {b.responsable}</span>
        {b.alcance === "terceros" && <span>· {b.dueno}</span>}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-1">
        <BadgeEstado estado={b.estado} atrasada={b.atrasada} />
        {b.estadoJornada === "ejecutada_parcial" && (
          <span className="rounded-full border border-finance px-1.5 py-0.5 text-[11px] text-finance">Parcial</span>
        )}
        {b.actaPendiente && (
          <span className="rounded-full border border-status-warning bg-status-warning-bg px-1.5 py-0.5 text-[11px]">Acta pendiente</span>
        )}
      </div>
    </button>
  );
}

function Burbuja({ b, onAbrir }: { b: BurbujaTablero; onAbrir: (b: BurbujaTablero) => void }) {
  const c = CERTEZA[b.certeza];
  const act = etiquetaActividad(b.actividad);
  const sufijoActa = b.actaPendiente ? " · acta pendiente" : "";
  return (
    <button type="button" onClick={() => onAbrir(b)}
      title={`${act} · ${c.etiqueta} · ${b.estado}${b.cabezas ? ` · ${b.cabezas} cab.` : ""}${sufijoActa}`}
      aria-label={`${act}, ${c.etiqueta}, ${b.estado}${sufijoActa}`}
      className={`inline-flex h-6 min-w-[1.5rem] items-center justify-center rounded-full border px-1 text-xs font-medium ${c.clase} ${
        b.atrasada && b.estado !== "hecha" ? "ring-1 ring-status-danger" : b.actaPendiente ? "ring-1 ring-status-warning" : ""
      }`}>
      {c.simbolo}{b.actaPendiente ? "!" : ""}
    </button>
  );
}

function ResumenPresupuestoAnual({ resumen }: { resumen: ResumenAnualPresupuesto }) {
  const tieneMonedas = resumen.monedas.length > 0;
  return (
    <section className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">
          Presupuesto y costos del período{" "}
          <span className="text-sm font-normal text-ink-secondary">· Estimado vs. Real por moneda</span>
        </h2>
        {(resumen.jornadasConDatosPendientes > 0 || resumen.jornadasConCostoRealPendiente > 0) && (
          <span className="text-xs text-ink-secondary">
            {resumen.jornadasConDatosPendientes > 0
              ? `${resumen.jornadasConDatosPendientes} con datos pendientes`
              : ""}
            {resumen.jornadasConDatosPendientes > 0 && resumen.jornadasConCostoRealPendiente > 0 ? " · " : ""}
            {resumen.jornadasConCostoRealPendiente > 0
              ? `${resumen.jornadasConCostoRealPendiente} con costo real pendiente`
              : ""}
          </span>
        )}
      </div>

      {!tieneMonedas ? (
        <NotaLinea>{"Todavía no hay precios de referencia ni comprobantes con unidad compatible y moneda identificada para este período."}</NotaLinea>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <TarjetaAlcancePresupuesto titulo="Hacienda propia" monedas={resumen.monedas} totales={resumen.propia} />
          <TarjetaAlcancePresupuesto titulo="Hacienda de terceros" monedas={resumen.monedas} totales={resumen.terceros} />
        </div>
      )}
    </section>
  );
}

function TarjetaAlcancePresupuesto({
  titulo,
  monedas,
  totales,
}: {
  titulo: string;
  monedas: string[];
  totales: ResumenAnualPresupuesto["propia"];
}) {
  const activas = monedas.filter((m) => totales[m]);
  return (
    <div className="rounded-md border border-border bg-surface p-3 text-sm space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-secondary">{titulo}</h3>
      {activas.length === 0 ? (
        <p className="text-xs text-ink-muted">Sin importes registrados.</p>
      ) : (
        <ul className="space-y-1.5 text-xs">
          {activas.map((m) => {
            const t = totales[m];
            return (
              <li key={m} className="rounded border border-border/70 bg-surface-sunken/40 p-2 space-y-0.5">
                <div className="flex items-center justify-between font-medium">
                  <span>{m}</span>
                  <span>
                    Estimado: {formatoImporte(t.estimado, m)} · Real:{" "}
                    {t.real > 0 ? formatoImporte(t.real, m) : "Pendiente"}
                  </span>
                </div>
                <div className="text-[11px] text-ink-secondary">
                  Insumos est. {formatoImporte(t.insumosEstimado, m)} · Honorarios est.{" "}
                  {formatoImporte(t.honorariosEstimado, m)}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function DetalleDrawer({
  burbuja,
  puedeRegistrar,
  puedePedir,
  presupuestoJornada,
  onGenerarPedido,
  pidiendo,
  onCerrar,
}: {
  burbuja: BurbujaTablero;
  puedeRegistrar: boolean;
  puedePedir: boolean;
  presupuestoJornada: PresupuestoJornada | null;
  onGenerarPedido: (pj: PresupuestoJornada) => void;
  pidiendo: boolean;
  onCerrar: () => void;
}) {
  const qTarea = useQuery({
    queryKey: ["agenda", burbuja.idTarea],
    queryFn: () => fetchTareaAgenda(burbuja.idTarea),
    enabled: burbuja.idTarea > 0,
  });
  const qJornada = useQuery({
    queryKey: ["jornada-sanidad", burbuja.idJornada],
    queryFn: () => fetchJornadaSanidad(burbuja.idJornada!),
    enabled: burbuja.idJornada != null,
  });
  const t = qTarea.data;
  const j = qJornada.data;
  const permiteCerrar = puedeRegistrar && t?.estado === "aprobada" && !t.anulado;
  const notaVisible = limpiarNotaNegocio(t?.nota ?? j?.nota);
  const tienePendienteClinico = /a confirmar|por ubicar/i.test(notaVisible);
  const faltantesEjecucion: string[] = [];
  if (!burbuja.fechaProgramada) faltantesEjecucion.push("Definir fecha programada (Por ubicar)");
  if (burbuja.estado === "prevista" || burbuja.estado === "reprogramada" || burbuja.estado === "pendiente") {
    faltantesEjecucion.push("Validación clínica (Veterinario o Administrador) y aprobación (Administrador)");
  } else if (burbuja.estado === "validada") {
    faltantesEjecucion.push("Aprobación (Administrador)");
  }
  const diffTexto = (d: number | null) => (d == null ? "sin dato" : d < 0 ? `−${Math.abs(d)}` : d > 0 ? `+${d}` : "0");
  return (
    <SideDrawer open title={burbuja.titulo} onClose={onCerrar}>
      <div className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs ${CERTEZA[burbuja.certeza].clase}`}>
            {CERTEZA[burbuja.certeza].simbolo} {CERTEZA[burbuja.certeza].etiqueta}
          </span>
          <BadgeEstado estado={burbuja.estado} atrasada={burbuja.atrasada} />
          {burbuja.estadoJornada && (
            <span className="rounded-full border border-border px-2 py-0.5 text-xs text-ink-secondary">
              {ESTADO_JORNADA_ETIQUETA[burbuja.estadoJornada]}
            </span>
          )}
          {burbuja.actaPendiente && (
            <span className="rounded-full border border-status-warning bg-status-warning-bg px-2 py-0.5 text-xs">
              Acta pendiente
            </span>
          )}
        </div>

        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt className="text-ink-secondary">Actividad</dt><dd>{etiquetaActividad(burbuja.actividad)}</dd>
          {burbuja.fechaProgramada && (<><dt className="text-ink-secondary">Fecha</dt><dd>{formatFecha(burbuja.fechaProgramada)}</dd></>)}
          {burbuja.ventanaOficialDesde && (
            <><dt className="text-ink-secondary">Ventana oficial</dt>
              <dd>{formatFecha(burbuja.ventanaOficialDesde)}{burbuja.ventanaOficialHasta ? ` al ${formatFecha(burbuja.ventanaOficialHasta)}` : ""}</dd></>)}
          <dt className="text-ink-secondary">Hacienda</dt>
          <dd>{burbuja.alcance === "terceros" ? `De terceros${burbuja.dueno ? ` · ${burbuja.dueno}` : ""}` : "Propia"}</dd>
          {burbuja.idJornada == null && burbuja.cabezas != null && (
            <><dt className="text-ink-secondary">Cabezas</dt><dd>{burbuja.cabezas}</dd></>
          )}
          {burbuja.idJornada != null && (
            <>
              <dt className="text-ink-secondary">Cabezas</dt>
              <dd>
                Previstas {j?.cabezasPrevistas ?? burbuja.cabezasPrevistas ?? "—"} · Preparadas{" "}
                {j?.cabezasPreparadas ?? burbuja.cabezasPreparadas ?? "—"} · Ejecutadas{" "}
                {j?.cabezasEjecutadas ?? burbuja.cabezasEjecutadas ?? 0}
              </dd>
              {(j?.saldoCampania ?? burbuja.saldoCampania) != null && (
                <>
                  <dt className="text-ink-secondary">Saldo de campaña</dt>
                  <dd>{j?.saldoCampania ?? burbuja.saldoCampania} cab.</dd>
                </>
              )}
            </>
          )}
          <dt className="text-ink-secondary">Responsable</dt><dd>{burbuja.responsable}</dd>
          {t?.enlace?.detalle && (<><dt className="text-ink-secondary">Resultado</dt><dd>{t.enlace.detalle}</dd></>)}
        </dl>

        {(qTarea.isLoading || qJornada.isLoading) && <p className="text-xs text-ink-secondary">Cargando el detalle…</p>}

        {notaVisible && (
          <div className={`rounded-md border p-2 text-xs space-y-1 ${
            tienePendienteClinico ? "border-status-warning bg-status-warning-bg" : "border-border bg-surface-sunken/40"
          }`}>
            <p className="font-medium text-ink-primary">
              {tienePendienteClinico ? "Detalle clínico · datos a confirmar / por ubicar" : "Detalle clínico y notas"}
            </p>
            <p className="text-ink-secondary break-words">{notaVisible}</p>
          </div>
        )}

        {burbuja.estado !== "hecha" && faltantesEjecucion.length > 0 && (
          <div className="rounded-md border border-border bg-surface-sunken/30 p-2 text-xs space-y-0.5">
            <p className="font-medium text-ink-primary">Antes de ejecutar</p>
            <p className="text-ink-secondary">{faltantesEjecucion.join(" · ")}.</p>
          </div>
        )}

        {j && j.tareas.length > 0 && (
          <div className="rounded-md border border-border p-2">
            <p className="text-xs font-medium text-ink-secondary">Intervenciones de la jornada</p>
            <ul className="mt-1 list-disc pl-4 text-xs">
              {j.tareas.map((it) => (
                <li key={it.idJornadaTarea}>{it.titulo}</li>
              ))}
            </ul>
          </div>
        )}

        {j && j.ejecuciones.length > 0 && (
          <div className="rounded-md border border-border p-2">
            <p className="text-xs font-medium text-ink-secondary">Ejecuciones registradas</p>
            <ul className="mt-1 list-disc pl-4 text-xs">
              {j.ejecuciones.map((ej) => (
                <li key={ej.idEjecucion}>
                  {formatFecha(ej.fechaEjecucion)} · {ej.cabezasEjecutadas} cab.
                  {ej.esParcial ? " (parcial)" : ""}
                </li>
              ))}
            </ul>
          </div>
        )}

        {j && j.actas.length > 0 && (
          <div className="rounded-md border border-border p-2">
            <p className="text-xs font-medium text-ink-secondary">Cierre con acta</p>
            <ul className="mt-1 list-disc pl-4 text-xs">
              {j.actas.map((a) => (
                <li key={a.idJornadaActa}>
                  Acta {a.cabezasActa} cab. · Dif. previstas {diffTexto(a.diferenciaContraPrevistas)} · Dif. ejecutadas {diffTexto(a.diferenciaContraEjecutadas)}
                </li>
              ))}
            </ul>
          </div>
        )}

        {t && t.seguimientos && t.seguimientos.length > 0 && (
          <div className="rounded-md border border-border p-2">
            <p className="text-xs font-medium text-ink-secondary">Seguimientos</p>
            <ul className="mt-1 list-disc pl-4 text-xs">
              {t.seguimientos.map((s) => (
                <li key={s.idSeguimiento}>{s.caravana} · {s.motivo}{s.cerrado ? " (cerrado)" : ""}</li>
              ))}
            </ul>
          </div>
        )}

        {presupuestoJornada && (presupuestoJornada.items.length > 0 || presupuestoJornada.comparacionPorMoneda.length > 0) && (
          <div className="rounded-md border border-border p-2 space-y-2">
            <p className="text-xs font-medium text-ink-secondary">Insumos, stock y costos</p>
            {presupuestoJornada.items.length > 0 && (
              <ul className="space-y-1.5 text-xs">
                {presupuestoJornada.items.map((it, idx) => (
                  <li key={it.idNecesidad ?? idx} className="rounded border border-border/60 p-1.5 space-y-0.5">
                    <div className="font-medium">
                      {it.concepto}{" "}
                      <span className="font-normal text-ink-secondary">
                        ({it.tipo === "honorario" ? "Honorarios" : "Insumo"})
                      </span>
                    </div>
                    <div>
                      Previsto:{" "}
                      {it.cantidadPrevista != null
                        ? `${it.cantidadPrevista}${it.unidad ? ` ${it.unidad}` : ""}`
                        : "Pendiente"}
                      {it.formula ? ` (${it.formula})` : ""}
                    </div>
                    {it.stockDisponible != null && (
                      <div>
                        Stock disponible: {it.stockDisponible}{it.unidad ? ` ${it.unidad}` : ""}
                        {it.faltante != null && it.faltante > 0 && (
                          <span className="ml-1 font-medium text-status-danger">
                            · Faltan {it.faltante}{it.unidad ? ` ${it.unidad}` : ""}
                          </span>
                        )}
                      </div>
                    )}
                    {it.costoEstimado != null && it.moneda && (
                      <div>Estimado: {formatoImporte(it.costoEstimado, it.moneda)}</div>
                    )}
                    {it.datosPendientes.length > 0 && (
                      <div className="text-[11px] text-ink-secondary">
                        Pendiente: {it.datosPendientes.join(" ")}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}

            {presupuestoJornada.comparacionPorMoneda.length > 0 && (
              <div className="border-t border-border pt-1.5 text-xs space-y-0.5">
                {presupuestoJornada.comparacionPorMoneda.map((c) => (
                  <div key={c.moneda}>
                    <strong>{c.moneda}:</strong> Estimado {formatoImporte(c.estimado, c.moneda)} · Real{" "}
                    {formatoImporte(c.real, c.moneda)}
                  </div>
                ))}
              </div>
            )}

            {presupuestoJornada.estadoCostoReal !== "verificado" &&
              presupuestoJornada.motivosCostoRealPendiente.length > 0 && (
                <p className="text-[11px] text-ink-secondary">
                  Costo real: {presupuestoJornada.motivosCostoRealPendiente.join(" ")}
                </p>
              )}

            {puedePedir && presupuestoJornada.faltantes.length > 0 && (
              <button
                type="button"
                disabled={pidiendo}
                onClick={() => onGenerarPedido(presupuestoJornada)}
                className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-7 px-2.5 text-xs"
              >
                {pidiendo ? "Armando…" : "Generar pedido manual"}
              </button>
            )}
          </div>
        )}

        {burbuja.idTarea > 0 && (
          <div className="border-t border-border pt-3">
            <Link href={`/ganaderia/sanidad/agenda?tarea=${burbuja.idTarea}`}
              className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm inline-block leading-8">
              {permiteCerrar ? "Registrar lo hecho" : "Ver en la agenda"}
            </Link>
          </div>
        )}
      </div>
    </SideDrawer>
  );
}
