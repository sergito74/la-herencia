'use client';
import { Saldo } from "@/components/ui/Saldo";
import { CuotasInfo } from './CuotasInfo';
import { useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { SoloLectura } from '@/components/auth/SoloLectura';
import { formatFecha, formatMoneda } from '@/lib/format';
import { facturasAPagar, pagosEnCamino, type FacturaAPagar } from '@/services/ordenesPagoApi';
import { boton, campo } from './FormularioOrdenPago';
import { TiraIndicadores } from '@/components/ui/TiraIndicadores';
import { Segmentos } from '@/components/ui/Segmentos';

// Plazos de la deuda por vencer (Sergio 10-11/12/2026): documentos impagos más pagos que todavía no se debitaron.
const PLAZOS = [
  { id: 'vencido', titulo: 'Vencido', hasta: -1 }, { id: '30', titulo: '0 a 30 días', hasta: 30 },
  { id: '60', titulo: '31 a 60 días', hasta: 60 }, { id: '90', titulo: '61 a 90 días', hasta: 90 },
  { id: '180', titulo: '91 a 180 días', hasta: 180 }, { id: 'mas', titulo: 'Más de 180 días', hasta: Infinity },
] as const;
type Plazo = (typeof PLAZOS)[number]['id'];
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
function diasHasta(fecha: string | null | undefined): number {
  if (!fecha) return -1;
  const hoy = new Date(); hoy.setHours(0, 0, 0, 0);
  return Math.round((new Date(`${fecha.slice(0, 10)}T00:00:00`).getTime() - hoy.getTime()) / 86400000);
}
function plazoDe(fecha: string | null | undefined): Plazo {
  const d = diasHasta(fecha);
  return d < 0 ? 'vencido' : PLAZOS.find(p => p.id !== 'vencido' && d <= p.hasta)!.id;
}

type Seleccion = { idContacto: number; proveedor: string | null; facturas: Record<number, number> };

/** Facturas a pagar de todos los proveedores, ordenadas por vencimiento (la vencida más vieja primero). Desde acá
 * se eligen las facturas de un proveedor y se arranca la orden de pago. */
export function FacturasAPagar({ idContacto, crearOrden }: { idContacto: number | null; crearOrden: (s: Seleccion) => void }) {
  const qc = useQueryClient();
  const [soloVencidas, setSoloVencidas] = useState(false);
  const [verTodas, setVerTodas] = useState(false);
  const [buscar, setBuscar] = useState('');
  const [sel, setSel] = useState<Seleccion | null>(null);
  const [plazo, setPlazo] = useState<Plazo | null>(null);
  const [vista, setVista] = useState<'lista' | 'mes'>('lista');
  const q = useQuery({ queryKey: ['facturas-a-pagar'], queryFn: () => facturasAPagar(), staleTime: 60_000 });
  const camino = useQuery({ queryKey: ['pagos-en-camino', q.dataUpdatedAt], queryFn: pagosEnCamino, enabled: q.isSuccess });
  const filas = useMemo(() => (q.data ?? []).filter(f =>
    (!idContacto || f.idContacto === idContacto) && (!soloVencidas || f.diasVencida > 0) && (!plazo || plazoDe(f.vencimiento) === plazo) && (verTodas || f.estado === 'a pagar' || f.estado === 'sueldo') &&
    (!buscar || `${f.proveedor ?? ''} ${f.numero ?? ''}`.toLowerCase().includes(buscar.toLowerCase()))), [q.data, idContacto, soloVencidas, verTodas, buscar, plazo]);
  // lo que sale en plata: documentos a pagar (sin tarjeta, débitos ni canjes) y pagos que esperan el débito, por su fecha
  const salidas = useMemo(() => [
    ...(q.data ?? []).filter(f => (f.estado === 'a pagar' || f.estado === 'sueldo') && f.saldo > 0 && (!idContacto || f.idContacto === idContacto))
      .map(f => ({ fecha: f.vencimiento, pesos: f.saldo, usd: f.saldoUsd ?? 0 })),
    ...(camino.data ?? []).filter(c => !idContacto || c.idContacto === idContacto).map(c => ({ fecha: c.fechaPago ?? c.fecha, pesos: c.importe, usd: 0 })),
  ], [q.data, camino.data, idContacto]);
  const porMes = useMemo(() => {
    const m = new Map<string, { pesos: number; usd: number; n: number }>();
    salidas.forEach(x => {
      const k = diasHasta(x.fecha) < 0 ? 'vencido' : x.fecha!.slice(0, 7);
      const v = m.get(k) ?? { pesos: 0, usd: 0, n: 0 };
      m.set(k, { pesos: v.pesos + x.pesos, usd: v.usd + x.usd, n: v.n + 1 });
    });
    let acum = 0;
    return [...m.entries()].sort(([a], [b]) => (a === 'vencido' ? -1 : b === 'vencido' ? 1 : a.localeCompare(b)))
      .map(([mes, v]) => { acum += v.pesos; return { mes, ...v, acum }; });
  }, [salidas]);
  const total = filas.reduce((a, f) => a + f.saldo, 0);
  const vencido = filas.filter(f => f.diasVencida > 0).reduce((a, f) => a + f.saldo, 0);
  const totalSel = sel ? Object.values(sel.facturas).reduce((a, b) => a + b, 0) : 0;

  function tildar(f: FacturaAPagar, on: boolean) {
    setSel(prev => {
      const base = prev && prev.idContacto === f.idContacto ? prev : { idContacto: f.idContacto, proveedor: f.proveedor, facturas: {} };
      const facturas = { ...base.facturas };
      if (on) facturas[f.idCompra] = f.disponible; else delete facturas[f.idCompra];
      return Object.keys(facturas).length ? { ...base, facturas } : null;
    });
  }

  async function recalcular() {
    await qc.fetchQuery({ queryKey: ['facturas-a-pagar'], queryFn: () => facturasAPagar(true) });
  }

  return <section className="space-y-2" aria-label="Facturas a pagar">
    <div className="flex min-h-[2.125rem] flex-wrap items-center gap-x-3 gap-y-1.5">
      <input aria-label="Buscar" className={`${campo} h-8 w-64 py-0`} value={buscar} placeholder="Buscar proveedor o número" onChange={e => setBuscar(e.target.value)} />
      <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={soloVencidas} onChange={e => setSoloVencidas(e.target.checked)} /> Solo vencidas</label>
      <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={verTodas} onChange={e => setVerTodas(e.target.checked)} /> <span title="Ver también lo que no se paga en plata: tarjeta, débitos del banco y canjes de granos">Incluir tarjeta, débitos y canjes</span></label>
      <Segmentos<'lista' | 'mes'> size="sm" etiqueta="Ver" valor={vista} onChange={setVista}
        opciones={[{ id: 'lista', label: 'Documentos' }, { id: 'mes', label: 'Por mes' }]} />
      <button className="inline-flex h-8 items-center rounded-md border border-border bg-surface px-3 text-sm font-medium hover:bg-surface-sunken" disabled={q.isFetching} onClick={recalcular}>{q.isFetching ? 'Calculando…' : 'Recalcular'}</button>
      <p className="ml-auto text-sm"><strong>{filas.length}</strong> facturas · Total {formatMoneda(total)} · <span className="text-status-danger">Vencido {formatMoneda(vencido)}</span></p>
    </div>
    <TiraIndicadores items={PLAZOS.map(p => {
      const xs = salidas.filter(x => plazoDe(x.fecha) === p.id);
      const pesos = xs.reduce((a, x) => a + x.pesos, 0), usd = xs.reduce((a, x) => a + x.usd, 0);
      return { titulo: p.titulo, valor: formatMoneda(pesos), pie: usd ? `incluye ${formatMoneda(usd, 'Dolares')}` : undefined,
        aviso: p.id === 'vencido' && pesos > 0, activo: plazo === p.id, onClick: () => { setVista('lista'); setPlazo(plazo === p.id ? null : p.id); } };
    })} />
    {vista === 'mes' && <section className="overflow-auto rounded-md border border-border bg-surface" aria-label="A pagar por mes">
      <table className="w-full text-xs leading-tight"><thead className="bg-surface-sunken"><tr>
        <th className="px-2 py-1.5 text-left">Mes</th><th className="px-2 py-1.5 text-right">Documentos y pagos</th><th className="px-2 py-1.5 text-right">A pagar</th><th className="px-2 py-1.5 text-right">Acumulado</th>
      </tr></thead><tbody>
        {porMes.map(g => <tr key={g.mes} className="border-t">
          <td className={`px-2 py-1.5 ${g.mes === 'vencido' ? 'text-status-danger font-medium' : ''}`}>{g.mes === 'vencido' ? 'Vencido' : `${MESES[Number(g.mes.slice(5, 7)) - 1]} ${g.mes.slice(0, 4)}`}</td>
          <td className="px-2 py-1.5 text-right">{g.n}</td>
          <td className="px-2 py-1.5 text-right whitespace-nowrap"><Saldo valor={g.pesos} />{g.usd ? <span className="block text-[11px] text-ink-secondary">incluye {formatMoneda(g.usd, 'Dolares')}</span> : null}</td>
          <td className="px-2 py-1.5 text-right whitespace-nowrap"><Saldo valor={g.acum} /></td>
        </tr>)}
      </tbody></table>
    </section>}
    {vista === 'lista' && <>
    {sel && <div className="sticky top-0 z-10 flex flex-wrap items-center gap-3 rounded border border-status-success/40 bg-status-success-bg p-3">
      <span><strong>{sel.proveedor}</strong> · {Object.keys(sel.facturas).length} facturas · {formatMoneda(totalSel)}</span>
      <SoloLectura><button className={boton} onClick={() => crearOrden(sel)}>Crear orden de pago</button></SoloLectura>
      <button className={campo} onClick={() => setSel(null)}>Limpiar selección</button>
      <span className="text-xs text-ink-secondary">Una orden es de un solo proveedor: al tildar una factura de otro, la selección cambia a ese proveedor.</span>
    </div>}
    {q.isLoading && <p>Calculando las facturas a pagar de todas las cuentas…</p>}
    {q.isError && <p role="alert" className="text-status-danger">{q.error.message}</p>}
    <section className="rounded-md border border-border bg-surface">
      <table className="w-full table-fixed text-xs leading-tight">
        <colgroup><col className="w-7" /><col className="w-36" /><col className="w-44" /><col /><col className="w-20" /><col className="w-36" /><col className="w-28" /><col className="w-32" /></colgroup>
        <thead className="sticky top-[var(--sticky-top,45px)] z-10 bg-surface-sunken"><tr>
          <th className="p-1"></th><th className="p-1 text-left">Vencimiento</th><th className="p-1 text-left">Proveedor</th><th className="p-1 text-left">Documento</th>
          <th className="p-1 text-left">Fecha</th><th className="p-1 text-right">Saldo</th><th className="p-1 text-right whitespace-nowrap">En otras órdenes</th><th className="p-1 text-right">Disponible</th>
        </tr></thead>
        <tbody>
          {filas.map((f, i) => {
            const tildada = sel?.idContacto === f.idContacto && f.idCompra in sel.facturas;
            return <tr key={`${f.origen ?? "Compras"}-${f.idCompra}-${i}`} className={`border-t ${tildada ? 'bg-status-success-bg' : ''}`}>
              <td className="p-1 align-top"><input type="checkbox" aria-label={`Seleccionar ${f.numero ?? 'factura'} de ${f.proveedor ?? ''}`} disabled={(f.origen ?? 'Compras') !== 'Compras' || f.disponible <= 0} checked={!!tildada} onChange={e => tildar(f, e.target.checked)} /></td>
              <td className={`p-1 align-top ${f.diasVencida > 0 ? 'text-status-danger font-medium' : ''}`}><span className="whitespace-nowrap">{formatFecha(f.vencimiento)}</span><span className="block truncate text-[11px] font-normal"><span className="text-ink-secondary">{f.condicion === 'Contado' ? 'Contado' : 'A plazo'}</span><CuotasInfo f={f} />{f.diasVencida > 0 && <span className="ml-1.5">vencida hace {f.diasVencida} días</span>}</span></td>
              <td className="p-1 align-top break-words">{f.proveedor}
                {f.estado === 'tarjeta' && <span className="block text-[11px] text-ink-secondary">Se paga con tarjeta: queda saldada al cargar el resumen</span>}
                {f.estado === 'canje' && <span className="block text-[11px] text-status-success">Canje de granos{f.canjeGrano && f.canjeGrano !== 'Granos' ? ` (${f.canjeGrano}${f.campaniaCanje ? ' ' + f.campaniaCanje : ''})` : ''}{f.contratoCanje ? ` · contrato ${f.contratoCanje}` : ''}: se paga con granos</span>}
                {f.suspendida && <span className="block text-[11px] text-status-warning">Factura suspendida</span>}
                {f.estado === 'debito' && <span className="block text-[11px] text-ink-secondary">Lo debita el banco</span>}
                {f.estado === 'sueldo' && <span className="block text-[11px] text-ink-secondary">Sueldo</span>}
                {!!f.enCamino && <span className="block text-[11px] text-ink-secondary">Ya se le pagaron {formatMoneda(f.enCamino)} que esperan el resumen del banco</span>}
                {(f.origen ?? 'Compras') !== 'Compras' && <span className="block text-[11px] text-ink-secondary">{f.origen === 'Remuneraciones' ? 'Sueldo' : f.origen === 'Impuestos' ? 'Impuesto o tasa' : f.origen}</span>}</td>
              <td className="p-1 align-top break-words whitespace-normal">{(f.origen ?? 'Compras') === 'Compras' ? <a className="underline" href={`/compras/${f.idCompra}/editar`}>{f.numero || 'Sin número'}</a> : f.numero}</td>
              <td className="p-1 align-top">{formatFecha(f.fecha)}</td>
              <td className="p-1 align-top text-right whitespace-nowrap">{f.saldoUsd ? <>{formatMoneda(f.saldoUsd, 'Dolares')}<span className="block text-[11px] text-ink-secondary">{formatMoneda(f.saldo)} BNA hoy</span></> : formatMoneda(f.saldo)}</td>
              <td className="p-1 align-top text-right whitespace-nowrap">{f.reservado ? formatMoneda(f.reservado) : '—'}</td>
              <td className="p-1 align-top text-right whitespace-nowrap">{f.saldoUsd ? <>{formatMoneda(f.saldoUsd, 'Dolares')}<span className="block text-[11px] text-ink-secondary">{formatMoneda((f.origen ?? 'Compras') === 'Compras' ? f.disponible : f.saldo)}</span></> : (f.origen ?? 'Compras') === 'Compras' ? formatMoneda(f.disponible) : formatMoneda(f.saldo)}</td>
            </tr>;
          })}
        </tbody>
      </table>
      {!q.isLoading && filas.length === 0 && <p className="p-3 text-ink-secondary">No hay facturas a pagar con estos filtros.</p>}
    </section>
    {!!camino.data?.length && <section className="rounded-md border border-border bg-surface" aria-label="Pagos hechos que esperan el banco">
      <h3 className="p-3 font-medium">Pagados, esperando el resumen del banco</h3>
      <table className="w-full text-xs leading-tight"><thead className="sticky top-[var(--sticky-top,45px)] z-10 bg-surface-sunken"><tr>
        <th className="px-2 py-1.5 text-left">Proveedor</th><th className="text-left">Pago</th><th className="text-left">Fecha</th><th className="text-left">Débito previsto</th><th className="text-left">Concepto</th><th className="px-2 py-1.5 text-right">Importe</th>
      </tr></thead><tbody>
        {camino.data.map((c, i) => <tr key={i} className="border-t">
          <td className="px-2 py-1.5">{c.proveedor}</td><td>{c.tipo === 'echeq' ? `eCheq ${c.cheque ?? ''}` : 'Transferencia'}</td>
          <td>{formatFecha(c.fecha)}</td><td>{formatFecha(c.fechaPago)}{c.demorado && <span className="ml-1 font-medium text-status-danger">· no apareció en el banco</span>}</td><td>{c.concepto}</td><td className="px-2 py-1.5 text-right"><Saldo valor={c.importe} /></td>
        </tr>)}
      </tbody></table>
    </section>}
    </>}
  </section>;
}
