"use client";

import { Saldo } from "@/components/ui/Saldo";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { formatFecha, formatMoneda } from "@/lib/format";
import { fetchControlBanco } from "@/services/cuentasSociosApi";
import type { EstadoCuenta } from "@/components/cajas-efectivo/EncabezadoCuenta";

const MEDIO: Record<string, string> = { "Banco Nacion": "bna", Galicia: "galicia", "Mercado Pago": "mercado-libre" };

/** La cuenta de socio es la oficial; el contacto solo marca los movimientos de banco. Este control muestra los
 * movimientos de banco del socio que todavía no tienen su asiento (mismo importe, ±5 días).
 * 17/12/2026: se muestra como un indicador del encabezado; el detalle se despliega debajo. */
export function useControlBancoSocio(idSocio: number): { estado?: EstadoCuenta; panel: React.ReactNode } {
  const q = useQuery({ queryKey: ["cuenta-socio", idSocio, "control-banco"], queryFn: () => fetchControlBanco(idSocio) });
  const [abierto, setAbierto] = useState(false);
  const d = q.data;
  if (!d || d.idContacto == null) return { panel: null };
  const ok = d.sinAsiento.length === 0;
  const condominio = d.enCuentaCondominio.length > 0 && (
    <> {d.enCuentaCondominio.length} son retiros de aportes del Condominio con su asiento en la cuenta del Condominio
      {d.enCuentaCondominio.some((x) => x.diferencia) && <> (redondeo: {d.enCuentaCondominio.filter((x) => x.diferencia).map((x) => `${formatFecha(x.fecha)} ${formatMoneda(x.diferencia)}`).join(", ")})</>}.</>
  );
  if (ok) return {
    estado: { tono: "ok", texto: "Banco conciliado", detalle: <p>{d.conAsiento} de {d.banco} movimientos de banco del socio tienen su asiento.{condominio}</p> },
    panel: null,
  };
  return {
    estado: {
      tono: "pendiente",
      texto: `${d.sinAsiento.length} sin asiento · ${formatMoneda(d.sinAsiento.reduce((s, x) => s + x.importe, 0))}`,
      onClick: () => setAbierto((v) => !v),
    },
    panel: abierto && (
      <section className="rounded-md border border-status-warning/40 bg-status-warning-bg px-3 py-2 text-sm">
        <p className="text-xs text-ink-secondary">Movimientos de banco del socio sin asiento. Cargalo con «Nuevo asiento» (ingreso a Giamigli = Haber del socio; egreso = Debe) o corregí el contacto del movimiento.{condominio}</p>
        <table className="mt-1 min-w-full">
          <thead className="text-left text-xs uppercase text-ink-secondary">
            <tr><th className="py-1">Fecha</th><th>Banco</th><th>Sentido</th><th className="text-right">Importe</th><th /></tr>
          </thead>
          <tbody className="divide-y divide-border">
            {d.sinAsiento.map((x) => (
              <tr key={`${x.origen}-${x.idOrigen}`}>
                <td className="py-1">{formatFecha(x.fecha)}</td>
                <td>{x.origen}</td>
                <td>{x.sentido}</td>
                <td className="font-data text-right tabular-nums"><Saldo valor={x.importe} /></td>
                <td className="pl-3">
                  {MEDIO[x.origen] && <a className="underline" href={`/finanzas/tesoreria?medio=${MEDIO[x.origen]}&highlight=${x.idOrigen}`}>Ver en el banco</a>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    ),
  };
}
