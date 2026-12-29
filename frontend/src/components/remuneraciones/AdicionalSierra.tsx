"use client";

import { MoneyInput } from "@/components/ui/MoneyInput";
import Link from "next/link";
import { useId, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiPost, apiPut } from "@/services/apiClient";
import { registrarPagoAdicionalCaja } from "@/services/remuneracionesApi";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { useAuth } from "@/components/auth/AuthContext";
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
  puedeEditar: boolean;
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
  tieneCalculo: boolean;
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
  const { usuario } = useAuth();
  const fechaInputId = useId();
  const redondeoId = useId();
  const [abierto, setAbierto] = useState(false);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [redondeo, setRedondeo] = useState<string | null>(null);
  const [editandoCaja, setEditandoCaja] = useState(false);
  const [cuentaCaja, setCuentaCaja] = useState<"A" | "B">("B");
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

  const subtotal = d ? d.adicional + d.feriados : 0;
  const ajuste = redondeo === null ? d?.redondeo ?? 0 : Number(redondeo);
  const ajusteValido = redondeo === null || /^-?\d+(\.\d{1,2})?$/.test(redondeo);
  const total = Math.round((subtotal + ajuste) * 100) / 100;
  const importeCaja = editandoCaja && d?.pagoCaja?.IdPagoEfectivo === null
    ? Math.abs(d.pagoCaja.Importe)
    : d?.adicionalSeparado
    ? d.registradoSeparado
    : d?.tieneCalculo || d?.registrado
      ? d.registrado
      : d?.pagoCaja ? Math.abs(d.pagoCaja.Importe) : d?.totalAdicional ?? 0;
  const ajustePendiente = redondeo !== null && ajuste !== d?.redondeo;
  const puedeEditarAjuste = d?.puedeGuardar && usuario?.rol !== "Lectura";

  async function actualizarCuentas() {
    await Promise.all(["cc-saldo", "cc-movimientos", "cc-saldos"].map((key) =>
      qc.invalidateQueries({ queryKey: [key] })
    ));
  }

  async function guardar() {
    setOcupado(true);
    setError("");
    try {
      await apiPost(ruta, { redondeo: ajuste });
      await refetch();
      setRedondeo(null);
      await qc.invalidateQueries({ queryKey: ["remuneraciones"] });
      await qc.invalidateQueries({ queryKey: ["trabajos-eventuales"] });
      await actualizarCuentas();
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
      const body = { fecha: fechaPagoCaja, cuenta: cuentaCaja };
      if (editandoCaja && d?.pagoCaja) {
        await apiPut(`${ruta}/pago-caja/${d.pagoCaja.IdMovimiento}`, body);
      } else {
        await registrarPagoAdicionalCaja(idSalario, body);
      }
      await refetch();
      setEditandoCaja(false);
      await qc.invalidateQueries({ queryKey: ["remuneraciones"] });
      await Promise.all(["caja-operativa", "caja-efectivo-saldo", "caja-efectivo-movimientos"].map((key) =>
        qc.invalidateQueries({ queryKey: [key] })
      ));
      await actualizarCuentas();
      showToast(editandoCaja ? "Asiento de caja actualizado." : "Pago registrado en Caja Giamigli SA.", "success");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error al registrar el pago en caja");
    } finally {
      setOcupado(false);
    }
  }

  const contenido = (
    <div className="space-y-3">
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
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink-primary">
                {formatMoneda(d.netoRecibo)}
              </div>
            </div>
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Adicional 30%</div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink-primary">
                {formatMoneda(d.adicional)}
              </div>
            </div>
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Feriados 8,5%</div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink-primary">
                {formatMoneda(d.feriados)}
              </div>
            </div>
            <div className="rounded-lg border border-border/80 bg-surface-sunken/50 px-3 py-2">
              <label htmlFor={puedeEditarAjuste ? redondeoId : undefined} className="text-[11px] font-medium text-ink-secondary">Redondeo</label>
              {puedeEditarAjuste ? <>
                <MoneyInput
                  moneda="Pesos"
                  className={`${filterInputClass} mt-1 w-full text-right`}
                  value={redondeo === null ? d.redondeo : Number(redondeo)}
                  onChange={(n) => setRedondeo(String(Math.round(n * 100) / 100))}
                />
                <Button variant="ghost" size="sm" disabled={ocupado} onClick={() => setRedondeo(String(Math.round(subtotal / 1000) * 1000 - subtotal))}>
                  Redondear a $1.000
                </Button>
              </> : <div className="mt-0.5 text-sm font-semibold tabular-nums text-ink-primary">{formatMoneda(d.redondeo)}</div>}
            </div>
            <div className="rounded-lg border border-finance/30 bg-finance-light/50 px-3 py-2">
              <div className="text-[11px] font-medium text-finance">Total adicional</div>
              <div className="mt-0.5 text-base font-bold tabular-nums text-finance">
                {ajusteValido ? formatMoneda(total) : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-border bg-surface px-3 py-2">
              <div className="text-[11px] font-medium text-ink-secondary">Total a cobrar</div>
              <div className="mt-0.5 text-base font-bold tabular-nums text-ink-primary">
                {ajusteValido ? formatMoneda(d.netoRecibo + total) : "—"}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-secondary">
            <span>
              Período: <strong className="font-medium text-ink-primary">{d.periodo}</strong> · Ya en liquidación:{" "}
              <strong className="font-medium tabular-nums text-ink-primary">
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
                {d.puedeGuardar && (d.registrado !== total || ajustePendiente) && (
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={ocupado || !ajusteValido || total < 0}
                    onClick={guardar}
                  >
                    {ocupado ? "Guardando…" : "Guardar adicional en liquidación"}
                  </Button>
                )}
              </SoloLectura>
            </div>
          </div>

          <div className="border-t border-border pt-3">
            <div className="mb-2 text-xs font-semibold text-ink-primary">
              Pago en efectivo · Caja Giamigli SA
            </div>
            {d.pagoCaja && !editandoCaja ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-status-success/40 bg-status-success-bg px-3.5 py-2.5 text-xs text-status-success">
                <div className="space-y-0.5">
                  <p className="font-semibold">Pago registrado en Caja Efectivo</p>
                  <p>
                    Fecha: {formatFecha(d.pagoCaja.Fecha)} · Cuenta {d.pagoCaja.Cuenta} · Importe:{" "}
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
                {d.pagoCaja.puedeEditar && <SoloLectura>
                  <Button variant="secondary" size="sm" onClick={() => {
                    const pago = d.pagoCaja;
                    if (!pago) return;
                    setFechaPagoCaja(pago.Fecha);
                    setCuentaCaja(pago.Cuenta === "A" || pago.Cuenta === "White" ? "A" : "B");
                    setEditandoCaja(true);
                    setError("");
                  }}>
                    Editar asiento
                  </Button>
                </SoloLectura>}
              </div>
            ) : (
              <div className="flex flex-wrap items-end justify-between gap-3 rounded-lg border border-status-warning/40 bg-status-warning-bg px-3.5 py-3">
                <div className="flex flex-col gap-1.5">
                  <label htmlFor={fechaInputId} className="text-xs font-medium text-ink-primary">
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
                  <label className="flex flex-col gap-1.5 text-xs font-medium text-ink-primary">
                    Cuenta de caja
                    <select className={filterInputClass} value={cuentaCaja} onChange={(e) => setCuentaCaja(e.target.value === "A" ? "A" : "B")}>
                      <option value="A">Cuenta A</option>
                      <option value="B">Cuenta B</option>
                    </select>
                  </label>
                  {editandoCaja && <Button variant="secondary" size="sm" disabled={ocupado} onClick={() => setEditandoCaja(false)}>Cancelar</Button>}
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={ocupado || ajustePendiente || !ajusteValido || importeCaja <= 0}
                    className="w-auto"
                    onClick={pagarCaja}
                  >
                    {ocupado ? "Guardando…" : editandoCaja ? `Guardar asiento por ${formatMoneda(importeCaja)}` : `Hacer asiento de caja por ${formatMoneda(importeCaja)}`}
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
      <section className="rounded-lg border border-finance/25 bg-finance-light/30 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-ink-primary">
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
          <div className="mt-3 rounded-lg border border-border bg-surface p-4">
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
        <div className="mt-2 min-w-[26rem] rounded-lg border border-border bg-surface p-4 text-xs whitespace-normal shadow-lg">
          {contenido}
        </div>
      )}
    </div>
  );
}
