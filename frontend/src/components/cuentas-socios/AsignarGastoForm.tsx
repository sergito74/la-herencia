"use client";

import { Flotante } from "@/components/ui/Flotante";
import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { asignarGasto, fetchComprasParticularesCandidatas } from "@/services/cuentasSociosApi";
import { ApiError } from "@/services/apiClient";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { filterInputClass } from "@/components/ui/FilterBar";
import { useToast } from "@/components/ui/Toast";
import { formatMoneda, formatFecha } from "@/lib/format";

/** Acción "Asignar a un socio…" (021 US1, T020): busca compras
 * "particulares" (research.md §3) sin asignación vigente y genera el
 * movimiento de deuda en la cuenta del socio elegido. El importe puede
 * ser el total de la compra (100% personal) o solo una parte (split
 * parcial, cuando queda un remanente real de deuda con el proveedor). */
export function AsignarGastoForm({ idSocio, onAsignado, onCerrar }: { idSocio: number; onAsignado: () => Promise<void> | void; onCerrar?: () => void }) {
  const { showToast } = useToast();
  // 17/12/2026: con onCerrar se abre desde «Más acciones» del encabezado y se muestra en línea, sin botón propio.
  const enLinea = onCerrar != null;
  const [abiertoPropio, setAbierto] = useState(false);
  const abierto = enLinea || abiertoPropio;
  const [proveedor, setProveedor] = useState("");
  const [buscado, setBuscado] = useState("");
  const [motivo, setMotivo] = useState("");
  const [asignando, setAsignando] = useState<number | null>(null);
  const anclaPopover = useRef<HTMLDivElement>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["compras-particulares-candidatas", buscado],
    queryFn: () => fetchComprasParticularesCandidatas(buscado || undefined),
    enabled: abierto,
  });

  async function asignar(idCompra: number) {
    setAsignando(idCompra);
    try {
      await asignarGasto(idSocio, idCompra, motivo || undefined);
      showToast("Gasto asignado al socio.", "success");
      setAbierto(false);
      onCerrar?.();
      setMotivo("");
      await onAsignado();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "Error al asignar el gasto.", "danger");
    } finally {
      setAsignando(null);
    }
  }

  return (
    <SoloLectura>
      <div className="relative" ref={anclaPopover}>
        {!enLinea && <button
          type="button"
          onClick={() => setAbierto((v) => !v)}
          className="rounded border border-border px-3 py-1.5 text-sm hover:bg-surface-sunken"
        >
          {abierto ? "Cancelar" : "Asignar a un socio…"}
        </button>}

        {enLinea ? (
          <div className="space-y-2 rounded-md border border-border bg-surface p-3">
            <div className="flex justify-end"><button type="button" className="text-sm text-finance underline" onClick={onCerrar}>Cancelar</button></div>
            
<div>
            <p className="text-sm text-ink-secondary">
              Compras particulares (gastos personales pagados por la empresa, total o parcial) sin asignar todavía.
            </p>
            <input
              className={filterInputClass}
              placeholder="Filtrar por proveedor…"
              value={proveedor}
              onChange={(e) => setProveedor(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") setBuscado(proveedor);
              }}
            />
            <input
              className={filterInputClass}
              placeholder="Motivo (opcional)"
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
            />

            {isLoading && <p className="text-sm text-ink-secondary">Buscando…</p>}
            {isError && <p className="text-sm text-status-danger">Error al buscar compras.</p>}

            {data && data.compras.length === 0 && (
              <p className="text-sm text-ink-secondary">Sin compras particulares pendientes de asignar.</p>
            )}

            {data && data.compras.length > 0 && (
              <ul className="max-h-64 divide-y divide-border overflow-y-auto">
                {data.compras.map((c) => (
                  <li key={c.idCompra} className="flex items-center justify-between gap-2 py-2 text-sm">
                    <div>
                      <p className="font-medium">{c.proveedor ?? "—"}</p>
                      <p className="text-ink-secondary">
                        {formatFecha(c.fecha)} · {c.numeroDocumento ?? "—"} · {formatMoneda(c.importePersonal)}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={asignando === c.idCompra}
                      onClick={() => asignar(c.idCompra)}
                      className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-7 px-2.5 text-xs shrink-0"
                    >
                      {asignando === c.idCompra ? "…" : "Asignar"}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          </div>
        ) : (
        <Flotante ancla={anclaPopover} abierto={!!(abierto)} className="w-[28rem] space-y-3 rounded-md border border-border bg-surface p-4 shadow-lg">
          
<div>
            <p className="text-sm text-ink-secondary">
              Compras particulares (gastos personales pagados por la empresa, total o parcial) sin asignar todavía.
            </p>
            <input
              className={filterInputClass}
              placeholder="Filtrar por proveedor…"
              value={proveedor}
              onChange={(e) => setProveedor(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") setBuscado(proveedor);
              }}
            />
            <input
              className={filterInputClass}
              placeholder="Motivo (opcional)"
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
            />

            {isLoading && <p className="text-sm text-ink-secondary">Buscando…</p>}
            {isError && <p className="text-sm text-status-danger">Error al buscar compras.</p>}

            {data && data.compras.length === 0 && (
              <p className="text-sm text-ink-secondary">Sin compras particulares pendientes de asignar.</p>
            )}

            {data && data.compras.length > 0 && (
              <ul className="max-h-64 divide-y divide-border overflow-y-auto">
                {data.compras.map((c) => (
                  <li key={c.idCompra} className="flex items-center justify-between gap-2 py-2 text-sm">
                    <div>
                      <p className="font-medium">{c.proveedor ?? "—"}</p>
                      <p className="text-ink-secondary">
                        {formatFecha(c.fecha)} · {c.numeroDocumento ?? "—"} · {formatMoneda(c.importePersonal)}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={asignando === c.idCompra}
                      onClick={() => asignar(c.idCompra)}
                      className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-7 px-2.5 text-xs shrink-0"
                    >
                      {asignando === c.idCompra ? "…" : "Asignar"}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

        </Flotante>
        )}
      </div>
    </SoloLectura>
  );
}
