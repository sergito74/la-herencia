"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiPost } from "@/services/apiClient";
import { registrarPagoAdicionalCaja } from "@/services/remuneracionesApi";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { Button } from "@/components/ui/Button";
import { filterInputClass } from "@/components/ui/FilterBar";
import { formatFecha, formatMoneda } from "@/lib/format";
import { useToast } from "@/components/ui/Toast";

type PagoCajaInfo = {
  IdMovimiento: number;
  Fecha: string;
  Caja: string;
  Cuenta: string;
  Importe: number;
  Concepto: string;
  IdPagoEfectivo: number | null;
};

type Calculo = {
  netoRecibo: number;
  adicional: number;
  feriados: number;
  redondeo: number;
  totalAdicional: number;
  registrado: number;
  totalACobrar: number;
  periodo: string;
  adicionalSeparado: number | null;
  registradoSeparado: number;
  puedeGuardar: boolean;
  pagoCaja: PagoCajaInfo | null;
};

export function AdicionalSierra({
  idSalario,
  fechaSugerida,
  variante = "tabla",
}: {
  idSalario: number;
  fechaSugerida?: string;
  variante?: "tarjeta" | "tabla";
}) {
  const { showToast } = useToast();
  const fechaInputId = useId();
  const [abierto, setAbierto] = useState(false);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [fechaPagoCaja, setFechaPagoCaja] = useState(
    fechaSugerida ??
      new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Argentina/Buenos_Aires" }).format(new Date())
  );
  const qc = useQueryClient();
  const ruta = `/api/remuneraciones/${idSalario}/adicional`;
  const {
    data: d,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["adicional-sierra", idSalario],
    queryFn: () => apiGet<Calculo>(ruta),
    enabled: abierto,
  });

  const total = d?.totalAdicional ?? 0;

  async function guardar() {
    setOcupado(true);
    setError("");
    try {
      await apiPost(ruta, {});
      await refetch();
      await qc.invalidateQueries({ queryKey: ["remuneraciones"] });
      await qc.invalidateQueries({ queryKey: ["trabajos-eventuales"] });
      showToast("Adicional guardado en la liquidación.", "success");
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar el adicional");
    } finally {
      setOcupado(false);
    }
  }

  async function pagarCaja() {
    if (!fechaPagoCaja) {
      setError("Ingresá la fecha para el asiento de caja.");
      return;
    }
    setOcupado(true);
    setError("");
    try {
      await registrarPagoAdicionalCaja(idSalario, {
        fecha: fechaPagoCaja,
        cuenta: "B",
      });
      await refetch();
      await qc.invalidateQueries({ queryKey: ["remuneraciones"] });
      await qc.invalidateQueries({ queryKey: ["caja-operativa"] });
      showToast("Pago registrado en Caja Giamigli SA (Cuenta B) y cuenta corriente del empleado.", "success");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error al registrar el pago en caja");
    } finally {
      setOcupado(false);
    }
  }

  const contenido = (
    <div className="space-y-4">
      {isLoading ? (
        <p className="py-2 text-xs text-ink-secondary">Calculando adicional…</p>
      ) : isError || !d ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-status-danger/30 bg-status-danger-bg px-3 py-2 text-xs text-status-danger">
          <span>No se pudo consultar el adicional.</span>
          <Button variant="secondary" size="sm" onClick={() => refetch()}>
            Reintentar
          </Button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Neto recibo</div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink">
                {formatMoneda(d.netoRecibo)}
              </div>
            </div>
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Adicional 30%</div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink">
                {formatMoneda(d.adicional)}
              </div>
            </div>
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Feriados 8,5%</div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink">
                {formatMoneda(d.feriados)}
              </div>
            </div>
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Redondeo</div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink">
                {formatMoneda(d.redondeo)}
              </div>
            </div>
            <div className="rounded-lg border border-finance/30 bg-finance-light/50 px-3 py-2">
              <div className="text-[11px] font-medium text-finance">Total adicional</div>
              <div className="mt-0.5 text-base font-bold tabular-nums text-finance">
                {formatMoneda(total)}
              </div>
            </div>
            <div className="rounded-lg border border-border bg-surface px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Total a cobrar</div>
              <div className="mt-0.5 text-base font-bold tabular-nums text-ink">
                {formatMoneda(d.netoRecibo + total)}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-secondary">
            <span>
              Período: <strong className="font-medium text-ink">{d.periodo}</strong> · Ya en liquidación:{" "}
              <strong className="font-medium tabular-nums text-ink">
                {formatMoneda(d.registrado + d.registradoSeparado)}
              </strong>
              <span className="ml-1.5 text-[11px] italic">(partes redondeadas al múltiplo de $5)</span>
            </span>

            <div className="flex flex-wrap items-center gap-2">
              {d.adicionalSeparado && (
                <Link
                  className="text-xs font-medium text-finance hover:underline"
                  href={`/personal/remuneraciones?empleado=Marcelo%20Sierra&highlight=${d.adicionalSeparado}`}
                >
                  Ver adicional registrado
                </Link>
              )}
              <SoloLectura>
                {d.puedeGuardar && d.registrado !== total && (
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={ocupado || total <= 0}
                    onClick={guardar}
                  >
                    {ocupado ? "Guardando…" : "Guardar adicional en liquidación"}
                  </Button>
                )}
              </SoloLectura>
            </div>
          </div>

          <div className="border-t border-border pt-3">
            <div className="mb-2 text-xs font-semibold text-ink">
              Pago en efectivo · Caja Giamigli SA (Cuenta B)
            </div>
            {d.pagoCaja ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-status-success/40 bg-status-success-bg px-3.5 py-2.5 text-xs text-status-success">
                <div className="space-y-0.5">
                  <p className="font-semibold">Pago registrado en Caja Efectivo</p>
                  <p>
                    Fecha: {formatFecha(d.pagoCaja.Fecha)} · Importe:{" "}
                    <span className="font-semibold tabular-nums">
                      {formatMoneda(Math.abs(d.pagoCaja.Importe))}
                    </span>
                  </p>
                  <p className="text-[11px] opacity-90">{d.pagoCaja.Concepto}</p>
                </div>
                <Link
                  className="inline-flex items-center rounded-md border border-status-success/30 bg-surface px-2.5 py-1.5 text-xs font-medium text-finance transition-colors hover:bg-finance-light"
                  href={`/finanzas/cajas-efectivo/giamigli-sa?highlight=${d.pagoCaja.IdMovimiento}`}
                >
                  Ver movimiento en caja
                </Link>
              </div>
            ) : (
              <div className="flex flex-wrap items-end justify-between gap-3 rounded-lg border border-status-warning/40 bg-status-warning-bg px-3.5 py-3">
                <div className="flex flex-col gap-1.5">
                  <label htmlFor={fechaInputId} className="text-xs font-medium text-ink">
                    Fecha del pago en efectivo
                  </label>
                  <input
                    id={fechaInputId}
                    type="date"
                    className={`${filterInputClass} w-44 bg-surface`}
                    value={fechaPagoCaja}
                    onChange={(e) => setFechaPagoCaja(e.target.value)}
                  />
                </div>
                <SoloLectura>
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={ocupado || total <= 0}
                    className="w-auto"
                    onClick={pagarCaja}
                  >
                    {ocupado ? "Asentando en caja…" : `Hacer asiento de caja por ${formatMoneda(total)}`}
                  </Button>
                </SoloLectura>
              </div>
            )}
          </div>
        </>
      )}

      {error && (
        <p role="alert" className="rounded-md border border-status-danger/40 bg-status-danger-bg px-3 py-2 text-xs font-medium text-status-danger">
          {error}
        </p>
      )}
    </div>
  );

  if (variante === "tarjeta") {
    return (
      <section className="rounded-xl border border-finance/25 bg-finance-light/30 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-ink">
              Adicional fuera de recibo · Marcelo Sierra
            </h3>
            <p className="mt-0.5 text-xs text-ink-secondary">
              Cálculo del 30% + feriados 8,5% y asiento de egreso en efectivo de Caja Giamigli SA.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => setAbierto((v) => !v)}>
            {abierto ? "Ocultar cálculo" : "Calcular / Ver adicional"}
          </Button>
        </div>
        {abierto && (
          <div className="mt-4 rounded-xl border border-border bg-surface p-4 shadow-sm">
            {contenido}
          </div>
        )}
      </section>
    );
  }

  return (
    <div className="min-w-36">
      <Button variant="ghost" size="sm" onClick={() => setAbierto((v) => !v)}>
        {abierto ? "Cerrar adicional" : "Calcular / Ver adicional"}
      </Button>
      {abierto && (
        <div className="mt-2 min-w-[26rem] rounded-xl border border-border bg-surface p-4 text-xs whitespace-normal shadow-md">
          {contenido}
        </div>
      )}
    </div>
  );
}
