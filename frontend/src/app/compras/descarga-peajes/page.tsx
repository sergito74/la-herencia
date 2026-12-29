"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/components/auth/AuthContext";
import { CorridasTabla } from "@/components/boveda/CorridasTabla";
import { DocumentosTabla } from "@/components/boveda/DocumentosTabla";
import { formatFechaHora } from "@/lib/format";
import { ETIQUETA_CORRIDA } from "@/services/bovedaApi";
import { getCorridas, getDocumentos, getEstado, iniciarDescarga } from "@/services/descargaPeajesApi";

/** Compras › Descarga de peajes (037): TelepeajePlus, TelePASE, CEAMSE y AUBASA.
 * Desde 042 las credenciales, autorizaciones y la programación viven en la
 * Bóveda de portales (solo Administrador); esta vista conserva el permiso de Compras. */
export default function DescargaPeajesPage() {
  const { usuario } = useAuth();
  const qc = useQueryClient();
  const estado = useQuery({
    queryKey: ["descarga-peajes", "estado"],
    queryFn: getEstado,
    refetchInterval: (q) => (q.state.data?.enCurso ? 2000 : false),
  });
  const enCurso = estado.data?.enCurso ?? false;
  const pendientes = useQuery({
    queryKey: ["descarga-peajes", "documentos", "pendiente", enCurso],
    queryFn: () => getDocumentos("pendiente"),
  });
  const recientes = useQuery({
    queryKey: ["descarga-peajes", "documentos", "todos", enCurso],
    queryFn: () => getDocumentos(undefined, 20),
  });
  const corridas = useQuery({ queryKey: ["descarga-peajes", "corridas", enCurso], queryFn: () => getCorridas(40) });
  const descargar = useMutation({
    mutationFn: iniciarDescarga,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["descarga-peajes"] }),
  });
  const puedeDescargar = usuario?.rol !== "Lectura";

  return (
    <main className="mx-auto max-w-none space-y-3 px-4 py-2">
      <PageHeader titulo="Descarga de peajes" volver="/compras"
        ayuda="Las facturas se cargan solas en Compras cuando lo leído cierra al centavo con el total impreso; si no, quedan pendientes con el motivo.">
        {usuario?.rol === "Administrador" && (
          <Link href="/boveda" className="text-sm text-finance underline">Credenciales y programación</Link>
        )}
        {puedeDescargar && (
          <button type="button" disabled={enCurso || descargar.isPending} onClick={() => descargar.mutate()}
            className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm shrink-0">
            {enCurso ? "Descargando…" : "Descargar ahora"}
          </button>
        )}
      </PageHeader>
      {descargar.isError && <p className="text-sm text-status-danger">{descargar.error.message}</p>}
      {estado.isError && <p className="text-sm text-status-danger">No se pudo leer el estado de la descarga.</p>}

      <section className="rounded-md border border-border bg-surface p-4">
        <table className="w-full text-sm">
          <thead className="sticky top-[45px] z-10 bg-surface">
            <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-ink-muted">
              <th className="py-1.5 pr-3">Portal</th>
              <th className="py-1.5 pr-3">Configuración</th>
              <th className="py-1.5 pr-3">Última corrida</th>
              <th className="py-1.5 pr-3">Próxima corrida</th>
            </tr>
          </thead>
          <tbody>
            {(estado.data?.portales ?? []).map((p) => (
              <tr key={p.idPortal} className="border-b border-border/60">
                <td className="py-1.5 pr-3">{p.portal}</td>
                <td className="py-1.5 pr-3">
                  {!p.autorizado ? <span className="text-status-danger">Sin autorización</span>
                    : !p.credenciales ? <span className="text-status-danger">Faltan o fueron rechazadas las credenciales</span>
                    : "Lista"}
                </td>
                <td className="py-1.5 pr-3">
                  {p.ultimaCorrida
                    ? `${formatFechaHora(p.ultimaCorrida.inicio)} · ${ETIQUETA_CORRIDA[p.ultimaCorrida.estado] ?? p.ultimaCorrida.estado}`
                    : "—"}
                </td>
                <td className="py-1.5 pr-3">{p.proximaCorrida ? formatFechaHora(p.proximaCorrida) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-ink-muted">Las corridas programadas ocurren con la aplicación abierta.</p>
      </section>

      <section className="rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-base font-semibold">Pendientes de carga manual</h2>
        <DocumentosTabla documentos={pendientes.data?.items ?? []}
          vacio={pendientes.isLoading ? "Cargando…" : "No hay documentos pendientes."} conPortal />
      </section>
      <section className="rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-base font-semibold">Últimos documentos</h2>
        <DocumentosTabla documentos={recientes.data?.items ?? []} vacio="Todavía no se bajaron documentos." conPortal />
      </section>
      <section className="rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-base font-semibold">Corridas</h2>
        <CorridasTabla corridas={corridas.data?.items ?? []} conPortal />
      </section>
    </main>
  );
}
