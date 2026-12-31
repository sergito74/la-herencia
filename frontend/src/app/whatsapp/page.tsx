"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import Link from "next/link";

import { Button, buttonClass } from "@/components/ui/Button";
import { Callout } from "@/components/ui/Callout";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatCantidad, formatFecha } from "@/lib/format";
import {
  actualizarWhatsapp, buscarWhatsapp, fetchChatsWhatsapp, fetchEstadoWhatsapp, fetchMensajesWhatsapp,
  type MensajeWhatsapp, urlArchivoWhatsapp,
} from "@/services/whatsappApi";

/** Lector de la copia de WhatsApp (31/12/2026, Sergio): chats, búsqueda y las imágenes y documentos que llegaron,
 * leídos de la carpeta «WhatsApp La Herencia» de Google Drive. Solo lectura. */
export default function WhatsappPage() {
  const qc = useQueryClient();
  const estado = useQuery({ queryKey: ["wa-estado"], queryFn: fetchEstadoWhatsapp });
  const actualizar = useMutation({
    mutationFn: actualizarWhatsapp,
    onSuccess: () => qc.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith("wa-") }),
  });
  const hayBase = !!estado.data?.hayBase;
  const chats = useQuery({ queryKey: ["wa-chats"], queryFn: fetchChatsWhatsapp, enabled: hayBase });
  const [filtroChat, setFiltroChat] = useState("");
  const [idChat, setIdChat] = useState<number | null>(null);
  const [ver, setVer] = useState<"todo" | "archivos">("todo");
  const [texto, setTexto] = useState("");
  const [busqueda, setBusqueda] = useState("");

  const lista = useMemo(() => (chats.data ?? []).filter((c) => !filtroChat || c.nombre.toLowerCase().includes(filtroChat.toLowerCase())), [chats.data, filtroChat]);

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="WhatsApp" ayuda="Copia de tu WhatsApp: mensajes, imágenes y documentos. Las imágenes se leen de la carpeta «WhatsApp La Herencia» de Google Drive. Solo lectura."
        estado={estado.data?.descifrada ? <span className="text-xs text-ink-secondary">Copia del {formatFecha(estado.data.fechaCopia ?? null)} · {formatCantidad(estado.data.mensajes ?? 0)} mensajes</span> : undefined}>
        <Button size="sm" disabled={actualizar.isPending || !estado.data?.copiaDisponible} onClick={() => actualizar.mutate()}>
          {actualizar.isPending ? "Leyendo la copia…" : "Leer la copia más nueva"}
        </Button>
        <Link href="/whatsapp/telefonos" className={buttonClass("secondary", "sm")}>Teléfonos de los contactos</Link>
      </PageHeader>

      {estado.isLoading ? <LoadingState /> : estado.isError ? <ErrorState message="No se pudo leer el estado." onRetry={() => estado.refetch()} /> : (
        <div className="space-y-3">
          {actualizar.isError && <Callout tono="error" titulo="No se pudo leer la copia" resumen={(actualizar.error as Error).message} />}
          {!estado.data?.copiaDisponible && (
            <Callout tono="aviso" titulo="Todavía no hay copia en Drive" resumen="Copiá msgstore.db.crypt15 y la carpeta Media a «Mi unidad › WhatsApp La Herencia»." />
          )}
          {estado.data?.copiaDisponible && estado.data.desactualizada && !actualizar.isPending && (
            <Callout tono="info" titulo="Hay una copia más nueva en Drive" resumen={`del ${formatFecha(estado.data.fechaCopiaDisponible)}: tocá «Leer la copia más nueva».`} />
          )}
          {estado.data?.copiaDisponible && !estado.data.agendaDisponible && (
            <Callout tono="info" titulo="Sin agenda: los chats se ven con el número"
              resumen="Exportá los contactos del teléfono (app Contactos › Exportar a archivo .vcf) a la misma carpeta de Drive y volvé a leer la copia." />
          )}
          {hayBase && (
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,2.4fr)]">
              <section className="flex max-h-[calc(100vh-170px)] flex-col rounded-lg border border-border bg-surface">
                <div className="border-b border-border p-2">
                  <input value={filtroChat} onChange={(e) => setFiltroChat(e.target.value)} placeholder="Buscar chat o grupo"
                    className="w-full rounded-md border border-border px-2 py-1 text-sm" />
                </div>
                <ul className="min-h-0 flex-1 divide-y divide-border overflow-y-auto">
                  {chats.isLoading && <li className="p-3"><LoadingState rows={4} /></li>}
                  {lista.map((c) => (
                    <li key={c.id}>
                      <button type="button" onClick={() => { setIdChat(c.id); setBusqueda(""); setTexto(""); }}
                        className={`w-full px-3 py-1.5 text-left text-sm hover:bg-surface-sunken/60 ${idChat === c.id ? "bg-agro-light/60 font-medium" : ""}`}>
                        <span className="flex items-baseline justify-between gap-2">
                          <span className="truncate">{c.nombre}</span>
                          <span className="shrink-0 text-[11px] text-ink-muted">{formatFecha(c.ultimo)}</span>
                        </span>
                        <span className="text-[11px] text-ink-secondary">{c.grupo ? "Grupo · " : ""}{formatCantidad(c.mensajes)} {c.mensajes === 1 ? "mensaje" : "mensajes"}{c.archivos ? ` · ${formatCantidad(c.archivos)} ${c.archivos === 1 ? "archivo" : "archivos"}` : ""}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>

              <section className="flex max-h-[calc(100vh-170px)] min-h-[300px] flex-col rounded-lg border border-border bg-surface">
                <form className="flex flex-wrap items-center gap-2 border-b border-border p-2"
                  onSubmit={(e) => { e.preventDefault(); setBusqueda(texto.trim()); }}>
                  <input value={texto} onChange={(e) => setTexto(e.target.value)} placeholder={idChat ? "Buscar en este chat" : "Buscar en todos los chats"}
                    className="min-w-[220px] flex-1 rounded-md border border-border px-2 py-1 text-sm" />
                  <Button size="sm" type="submit" disabled={texto.trim().length < 2}>Buscar</Button>
                  {busqueda && <Button size="sm" type="button" onClick={() => { setBusqueda(""); setTexto(""); }}>Limpiar</Button>}
                  {idChat && !busqueda && (
                    <Segmentos etiqueta="Ver" size="sm" valor={ver} onChange={setVer}
                      opciones={[{ id: "todo", label: "Todo" }, { id: "archivos", label: "Solo imágenes y documentos" }]} />
                  )}
                </form>
                <div className="min-h-0 flex-1 overflow-y-auto p-3">
                  {busqueda ? <Busqueda texto={busqueda} idChat={idChat ?? undefined} onAbrir={(c) => { setIdChat(c); setBusqueda(""); }} />
                    : idChat ? <Conversacion key={`${idChat}-${ver}`} idChat={idChat} soloArchivos={ver === "archivos"} />
                      : <p className="text-sm text-ink-secondary">Elegí un chat o buscá un texto.</p>}
                </div>
              </section>
            </div>
          )}
        </div>
      )}
    </main>
  );
}

function Conversacion({ idChat, soloArchivos }: { idChat: number; soloArchivos: boolean }) {
  const [paginas, setPaginas] = useState<MensajeWhatsapp[][]>([]);
  const primera = useQuery({ queryKey: ["wa-msgs", idChat, soloArchivos], queryFn: () => fetchMensajesWhatsapp(idChat, undefined, soloArchivos) });
  const [cargando, setCargando] = useState(false);
  useEffect(() => setPaginas([]), [idChat, soloArchivos]);
  if (primera.isLoading) return <LoadingState rows={6} />;
  if (primera.isError) return <ErrorState message="No se pudieron leer los mensajes." onRetry={() => primera.refetch()} />;
  const todos = [...paginas.flat(), ...(primera.data ?? [])];
  const anteriores = async () => {
    if (!todos.length) return;
    setCargando(true);
    try {
      const mas = await fetchMensajesWhatsapp(idChat, todos[0].id, soloArchivos);
      setPaginas((p) => [mas, ...p]);
    } finally { setCargando(false); }
  };
  const sinMas = paginas.length > 0 && paginas[0].length === 0;
  return (
    <div className="space-y-2">
      {todos.length >= 150 && !sinMas && (
        <div className="text-center"><Button size="sm" disabled={cargando} onClick={anteriores}>{cargando ? "Cargando…" : "Ver mensajes anteriores"}</Button></div>
      )}
      {todos.length === 0 && <p className="text-sm text-ink-secondary">Sin mensajes.</p>}
      {todos.map((m) => <Mensaje key={m.id} m={m} />)}
    </div>
  );
}

function Busqueda({ texto, idChat, onAbrir }: { texto: string; idChat?: number; onAbrir: (idChat: number) => void }) {
  const r = useQuery({ queryKey: ["wa-buscar", texto, idChat], queryFn: () => buscarWhatsapp(texto, idChat) });
  if (r.isLoading) return <LoadingState rows={4} />;
  if (r.isError) return <ErrorState message="No se pudo buscar." onRetry={() => r.refetch()} />;
  if (!r.data?.length) return <p className="text-sm text-ink-secondary">Sin resultados para «{texto}».</p>;
  return (
    <div className="space-y-2">
      <p className="text-xs text-ink-secondary">{r.data.length >= 200 ? "Los 200 más nuevos" : `${r.data.length} resultados`} para «{texto}»</p>
      {r.data.map((m) => (
        <div key={m.id}>
          {!idChat && <button type="button" className="text-xs font-medium text-finance hover:underline" onClick={() => onAbrir(m.chat)}>{m.chatNombre}</button>}
          <Mensaje m={m} />
        </div>
      ))}
    </div>
  );
}

function Mensaje({ m }: { m: MensajeWhatsapp }) {
  const a = m.archivo;
  const imagen = a?.disponible && (a.mime?.startsWith("image/") ?? false);
  return (
    <div className={`flex ${m.deMi ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-[75%] rounded-lg border px-2.5 py-1.5 text-sm ${m.deMi ? "border-agro/30 bg-agro-light/40" : "border-border bg-surface"}`}>
        <div className="flex items-baseline gap-2 text-[11px] text-ink-secondary">
          <span className="font-medium text-ink-primary">{m.remitente}</span>
          <span>{m.fecha ? `${formatFecha(m.fecha)} ${m.fecha.slice(11, 16)}` : ""}</span>
        </div>
        {imagen && (
          <a href={urlArchivoWhatsapp(m.id)} target="_blank" rel="noreferrer">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={urlArchivoWhatsapp(m.id)} alt={a?.nombre ?? "imagen"} loading="lazy" className="mt-1 max-h-72 rounded border border-border" />
          </a>
        )}
        {a && !imagen && (
          a.disponible
            ? <a href={urlArchivoWhatsapp(m.id)} target="_blank" rel="noreferrer" className="mt-1 block text-finance hover:underline">📎 {a.nombre ?? m.tipo}</a>
            : <p className="mt-1 text-xs text-ink-muted">{m.tipo} no copiado a Drive{a.nombre ? ` (${a.nombre})` : ""}</p>
        )}
        {m.texto && <p className="whitespace-pre-wrap break-words">{m.texto}</p>}
      </div>
    </div>
  );
}
