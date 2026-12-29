"use client";

import { Flotante } from "@/components/ui/Flotante";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import {
  deleteTraspasoInterno,
  fetchEstadoTraspasoInterno,
  postTraspasoInterno,
} from "@/services/traspasosInternosTesoreriaApi";
import { ApiError } from "@/services/apiClient";
import { MEDIO_LABELS } from "@/components/tesoreria/MovimientosPorMedio";
import type { Medio } from "@/services/tesoreriaApi";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { useToast } from "@/components/ui/Toast";
import { formatFecha, formatMoneda } from "@/lib/format";

const MEDIOS_VINCULABLES: Medio[] = ["bna", "galicia", "mercado-libre", "efectivo", "valores-propios", "valores-recibidos"];

/**
 * Acción de vincular un movimiento de Tesorería con OTRO movimiento (de
 * cualquier medio) que representa el mismo traspaso interno de dinero entre
 * cuentas propias — sin ningún efecto contable (024-traspasos-internos-
 * tesoreria). `estadoExterno` es el `estadoConciliacion` unificado que ya
 * trae la fila del listado (5 valores, calculado por `estado_resolucion` en
 * el backend): si ya es `ya_reconocido`/`conciliado`/`parcialmente_conciliado`,
 * este componente no ofrece vincular (FR-006, mismo criterio que 023 con
 * `ya_reconocido` — la acción contraria no se ofrece cuando el movimiento ya
 * está resuelto por otra vía, remediación US2).
 */
export function VincularTraspasoInterno({
  medio,
  idMovimiento,
  estadoExterno,
}: {
  medio: Medio;
  idMovimiento: number;
  estadoExterno: string | null;
}) {
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [abierto, setAbierto] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [busquedaMedio, setBusquedaMedio] = useState<Medio>("galicia");
  const anclaPopover = useRef<HTMLDivElement>(null);
  const [busquedaId, setBusquedaId] = useState("");

  const habilitado = MEDIOS_VINCULABLES.includes(medio);
  const resueltoPorConciliacion =
    estadoExterno === "sin_documento" || estadoExterno === "inversion" || estadoExterno === "pase_caja" || estadoExterno === "ya_reconocido" || estadoExterno === "conciliado" || estadoExterno === "parcialmente_conciliado";

  const estadoQuery = useQuery({
    queryKey: ["traspaso-interno-estado", medio, idMovimiento],
    queryFn: () => fetchEstadoTraspasoInterno(medio, idMovimiento),
    enabled: habilitado && (abierto || estadoExterno === "traspaso_interno"),
  });

  if (!habilitado) return <span className="text-xs text-ink-secondary">—</span>;
  if (resueltoPorConciliacion) return <span className="text-xs text-ink-secondary">—</span>;

  function refrescar() {
    queryClient.invalidateQueries({ queryKey: ["traspaso-interno-estado", medio, idMovimiento] });
    queryClient.invalidateQueries({ queryKey: ["tesoreria-movimientos"] });
  }

  async function vincularCon(medioB: Medio, idMovimientoB: number) {
    setGuardando(true);
    try {
      await postTraspasoInterno(medio, idMovimiento, { medioB, idMovimientoB });
      showToast("Traspaso interno vinculado.", "success");
      setAbierto(false);
      refrescar();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "Error al vincular el traspaso interno.", "danger");
    } finally {
      setGuardando(false);
    }
  }

  async function deshacer() {
    setGuardando(true);
    try {
      await deleteTraspasoInterno(medio, idMovimiento);
      showToast("Vínculo de traspaso interno deshecho.", "success");
      refrescar();
    } catch (e) {
      showToast(e instanceof ApiError ? e.message : "Error al deshacer el vínculo.", "danger");
    } finally {
      setGuardando(false);
    }
  }

  if (estadoExterno === "traspaso_interno") {
    const contraparte = estadoQuery.data?.contraparte;
    return (
      <SoloLectura>
        <div className="flex items-center gap-2">
          {/* 19/11/2026: la contraparte va en el título (al pasar el mouse); en la celda no entraba y sin números internos. */}
          <span title={contraparte ? `Con ${MEDIO_LABELS[contraparte.medio]}: ${formatMoneda(contraparte.importe)}` : undefined}>
            <StatusBadge label={contraparte ? `Traspaso con ${MEDIO_LABELS[contraparte.medio]}` : "Traspaso interno"} tone="success" />
          </span>
          <button type="button" disabled={guardando} onClick={deshacer} className="text-xs text-finance underline disabled:opacity-50">
            {guardando ? "Deshaciendo…" : "Deshacer"}
          </button>
        </div>
      </SoloLectura>
    );
  }

  return (
    <SoloLectura>
      <div className="relative" ref={anclaPopover}>
        <button type="button" onClick={() => setAbierto((v) => !v)} className="text-xs text-finance hover:underline" title="Vincular con el movimiento de la otra cuenta (pase entre bancos o cajas)">
          {abierto ? "Cancelar" : "Traspaso"}
        </button>

        <Flotante ancla={anclaPopover} abierto={!!(abierto)} alinear="derecha" className="w-96 space-y-2 rounded-md border border-border bg-surface p-3 text-left text-xs shadow-lg">
<div>
            {estadoQuery.data && estadoQuery.data.candidatas.length > 0 && (
              <div className="space-y-1">
                <p className="font-medium text-ink-primary">Candidatas sugeridas:</p>
                {estadoQuery.data.candidatas.map((c) => (
                  <button
                    key={`${c.medio}-${c.idMovimiento}`}
                    type="button"
                    disabled={guardando}
                    onClick={() => vincularCon(c.medio, c.idMovimiento)}
                    className="block w-full rounded border border-border px-2 py-1 text-left hover:bg-surface-sunken disabled:opacity-50"
                  >
                    {MEDIO_LABELS[c.medio]} — {formatFecha(c.fecha)} — {formatMoneda(c.importe)}
                    {c.descripcion ? ` — ${c.descripcion}` : ""}
                  </button>
                ))}
              </div>
            )}

            <div className="space-y-1 border-t border-border pt-2">
              <p className="font-medium text-ink-primary">Buscar manualmente:</p>
              <div className="flex gap-1">
                <select
                  className="rounded-md border border-border px-1 py-1"
                  value={busquedaMedio}
                  onChange={(e) => setBusquedaMedio(e.target.value as Medio)}
                >
                  {MEDIOS_VINCULABLES.filter((m) => m !== medio).map((m) => (
                    <option key={m} value={m}>
                      {MEDIO_LABELS[m]}
                    </option>
                  ))}
                </select>
                <input
                  className="w-24 rounded-md border border-border px-1.5 py-1"
                  placeholder="Id movimiento"
                  value={busquedaId}
                  onChange={(e) => setBusquedaId(e.target.value)}
                />
                <button
                  type="button"
                  disabled={guardando || !busquedaId.trim()}
                  onClick={() => vincularCon(busquedaMedio, Number(busquedaId))}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm"
                >
                  Vincular
                </button>
              </div>
            </div>
          </div>
</Flotante>
      </div>
    </SoloLectura>
  );
}
