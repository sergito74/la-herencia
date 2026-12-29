"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { NumberInput } from "@/components/ui/NumberInput";
import { PageHeader } from "@/components/ui/PageHeader";
import { SideDrawer } from "@/components/ui/SideDrawer";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda, formatNumero } from "@/lib/format";
import { ApiError } from "@/services/apiClient";
import {
  confirmarCierre,
  corregirPrecioCierre,
  fetchCierre,
  leerPreciosCierre,
  type CategoriaCierre,
  type LecturaPrecios,
} from "@/services/ganaderiaApi";

/** Año de inicio del último ejercicio cerrado (abril a marzo): hasta marzo, el que terminó el 31/03 del año anterior. */
function ultimoEjercicioCerrado(): number {
  const hoy = new Date();
  return hoy.getMonth() >= 3 ? hoy.getFullYear() - 1 : hoy.getFullYear() - 2;
}

const etiqueta = (anio: number) => `${anio}/${String(anio + 1).slice(-2)}`;
const FUENTE: Record<string, string> = {
  "Cañuelas": "Mercado de Cañuelas", ESyC: "Entre Surcos y Corrales", "ESyC-Toros": "Entre Surcos y Corrales (reproductores)",
  Manual: "Cargado a mano",
};
const inputCls = "w-full rounded-md border border-border bg-surface px-2 py-1 text-sm";

/** 052 US3: valuación del stock de hacienda al cierre del ejercicio (valor neto de realización). */
export default function CierreGanaderoPage() {
  const { usuario } = useAuth();
  const esAdmin = usuario?.rol === "Administrador";
  const [anio, setAnio] = useState(ultimoEjercicioCerrado());
  const [lectura, setLectura] = useState<LecturaPrecios | null>(null);
  const [corrigiendo, setCorrigiendo] = useState<CategoriaCierre | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["ganaderia", "cierre", anio], queryFn: () => fetchCierre(anio) });

  const leer = useMutation({
    mutationFn: () => leerPreciosCierre(anio),
    onSuccess: (r) => { setLectura(r); setMensaje(null); qc.invalidateQueries({ queryKey: ["ganaderia", "cierre", anio] }); },
    onError: (e) => setMensaje(e instanceof ApiError ? e.message : "No se pudieron leer los precios."),
  });
  const confirmar = useMutation({
    mutationFn: () => confirmarCierre(anio, q.data!.huellaStock),
    onSuccess: () => { setMensaje("Valuación confirmada."); qc.invalidateQueries({ queryKey: ["ganaderia"] }); },
    onError: (e) => {
      setMensaje(e instanceof ApiError ? e.message : "No se pudo confirmar.");
      qc.invalidateQueries({ queryKey: ["ganaderia", "cierre", anio] });
    },
  });

  const columnas: DataTableColumn<CategoriaCierre>[] = [
    { key: "categoria", header: "Categoría", render: (c) => c.categoria },
    { key: "cabezas", header: "Cabezas", numeric: true, render: (c) => formatNumero(c.cabezas) },
    { key: "kg", header: "Kg por cabeza", numeric: true,
      render: (c) => `${formatNumero(c.kgCab, { max: 1 })}${c.kgEstimado ? " (estimado)" : ""}` },
    { key: "precio", header: "Precio por kg", numeric: true,
      render: (c) => (c.precioKg == null ? <span className="text-status-danger">Falta</span> : formatMoneda(c.precioKg)) },
    { key: "fuente", header: "Fuente", render: (c) => (
      <span>{c.fuente ? FUENTE[c.fuente] ?? c.fuente : "—"}{c.corregido ? " · corregido a mano" : ""}
        {c.fechaDato ? ` · ${formatFecha(c.fechaDato)}` : ""}</span>) },
    { key: "neto", header: "Valor neto", numeric: true, render: (c) => (c.valorNeto == null ? "—" : formatMoneda(c.valorNeto)) },
    { key: "usd", header: "Valor neto us$", numeric: true,
      render: (c) => (c.valorUSD == null ? "—" : formatMoneda(c.valorUSD, "Dolares")) },
    ...(esAdmin ? [{ key: "acciones", header: "", render: (c: CategoriaCierre) => (
      <button type="button" className="text-sm text-finance hover:underline" onClick={() => setCorrigiendo(c)}>
        Corregir precio</button>) }] : []),
  ];

  const d = q.data;
  return (
    <main className="mx-auto max-w-none space-y-3 px-4 py-2">
      <PageHeader titulo="Valuación al cierre" ayuda={
        "Valor neto de realización del stock propio al 31/03: cabezas × kg × precio de mercado, menos los gastos de venta "
        + "del ejercicio. Los precios se leen del Mercado de Cañuelas y de Entre Surcos y Corrales."}>
        <select className="rounded-md border border-border bg-surface px-2 py-1 text-sm" value={anio}
          onChange={(e) => { setAnio(Number(e.target.value)); setLectura(null); setMensaje(null); }}>
          {Array.from({ length: 12 }, (_, i) => ultimoEjercicioCerrado() + 1 - i).map((a) => (
            <option key={a} value={a}>Ejercicio {etiqueta(a)}</option>))}
        </select>
      </PageHeader>

      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState message="No se pudo armar la valuación." onRetry={() => q.refetch()} />}
      {d && (
        <>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span>Cierre al {formatFecha(d.fechaCierre)}</span>
            {d.vigente ? (
              <span className={`rounded-sm px-2 py-0.5 ${d.vigente.estado === "Confirmada" ? "bg-status-success-bg" : "bg-status-warning-bg"}`}>
                {d.vigente.estado === "Confirmada" ? "Confirmada" : "A reconfirmar: cambió el stock al cierre"}
                {d.vigente.origen === "InformadoEstudio" ? " · valores informados al Estudio" : ""}
                {" · "}{formatMoneda(d.vigente.valor)}
              </span>
            ) : <span className="rounded-sm bg-surface-sunken px-2 py-0.5">Sin confirmar</span>}
            {esAdmin && (
              <>
                <button type="button" disabled={leer.isPending} onClick={() => leer.mutate()}
                  className="h-8 rounded-md border border-border px-3 text-ink-primary hover:bg-surface-sunken">
                  {leer.isPending ? "Leyendo precios…" : "Leer precios"}</button>
                <button type="button" onClick={() => confirmar.mutate()}
                  disabled={confirmar.isPending || d.faltanPrecios.length > 0 || d.vigente?.estado === "Confirmada"}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm">Confirmar valuación</button>
              </>
            )}
          </div>
          {mensaje && <p className="text-sm">{mensaje}</p>}
          {lectura && lectura.noLeidos.length > 0 && (
            <div className="rounded-md border border-status-warning bg-status-warning-bg p-3 text-sm">
              <p className="font-medium">No se pudieron leer algunos precios:</p>
              <ul className="list-disc pl-5">{lectura.noLeidos.map((n) => <li key={n.categoria}>{n.categoria}: {n.mensaje}</li>)}</ul>
            </div>
          )}
          {d.avisos.length > 0 && <ul className="list-disc pl-5 text-sm text-ink-secondary">{d.avisos.map((a) => <li key={a}>{a}</li>)}</ul>}

          <DataTable columns={columnas} rows={d.categorias} keyField={(c) => c.idCategoria} page={1}
            pageSize={Math.max(d.categorias.length, 1)} total={d.categorias.length} onPageChange={() => undefined}
            emptyMessage="No hay stock propio al cierre." />

          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
            <dt className="text-ink-secondary">Valor bruto</dt><dd className="text-right">{formatMoneda(d.valorBruto)}</dd>
            <dt className="text-ink-secondary">Gastos de venta del ejercicio</dt>
            <dd className="text-right">{formatNumero(d.pctGastosVenta * 100, { min: 2, max: 2 })} %</dd>
            <dt className="text-ink-secondary">Valor neto</dt><dd className="text-right font-medium">{formatMoneda(d.valorNeto)}</dd>
            <dt className="text-ink-secondary">Valor neto us$</dt><dd className="text-right">{formatMoneda(d.valorUSD, "Dolares")}</dd>
            <dt className="text-ink-secondary">Resultado por producción us$</dt>
            <dd className="text-right">{d.produccionUSD == null ? "—" : formatMoneda(d.produccionUSD, "Dolares")}</dd>
            <dt className="text-ink-secondary">Resultado por tenencia us$</dt>
            <dd className="text-right">{d.tenenciaUSD == null ? "—" : formatMoneda(d.tenenciaUSD, "Dolares")}</dd>
          </dl>
        </>
      )}

      {corrigiendo && (
        <CorregirPrecio anio={anio} categoria={corrigiendo} onCerrar={() => setCorrigiendo(null)}
          onListo={() => { setCorrigiendo(null); qc.invalidateQueries({ queryKey: ["ganaderia", "cierre", anio] }); }} />
      )}
    </main>
  );
}

function CorregirPrecio({ anio, categoria, onCerrar, onListo }: {
  anio: number; categoria: CategoriaCierre; onCerrar: () => void; onListo: () => void;
}) {
  const [precio, setPrecio] = useState<number | null>(categoria.precioKg);
  const [fecha, setFecha] = useState(`${anio + 1}-03-31`);
  const [motivo, setMotivo] = useState("");
  const [respaldo, setRespaldo] = useState<File | null>(null);
  // Sin un precio leído de la página (fuente nula) hay que adjuntar el respaldo; si ya fue leído, alcanza el motivo.
  const sinLectura = !categoria.fuente;
  const guardar = useMutation({
    mutationFn: () => corregirPrecioCierre(anio, categoria.idCategoria, precio ?? 0, fecha, motivo, respaldo),
    onSuccess: onListo,
  });
  const falta = !precio || (sinLectura ? !respaldo : !motivo.trim());
  return (
    <SideDrawer open title={`Precio de ${categoria.categoria}`} onClose={onCerrar}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); guardar.mutate(); }}>
        <label className="block text-sm">Precio por kg
          <NumberInput value={precio} onChange={setPrecio} maxDecimales={2} className={inputCls} required /></label>
        <label className="block text-sm">Fecha del precio
          <input type="date" className={inputCls} value={fecha} onChange={(e) => setFecha(e.target.value)} required /></label>
        <label className="block text-sm">Motivo{!sinLectura ? " (obligatorio)" : ""}
          <input className={inputCls} value={motivo} onChange={(e) => setMotivo(e.target.value)}
            placeholder={sinLectura ? "Opcional" : "Por qué se cambia el precio leído"} /></label>
        <label className="block text-sm">Respaldo{sinLectura ? " (obligatorio)" : " (opcional)"}
          <input type="file" className={inputCls} onChange={(e) => setRespaldo(e.target.files?.[0] ?? null)} />
          {sinLectura && <span className="text-ink-secondary">Sin lectura de la página, adjuntá el comprobante del precio.</span>}
        </label>
        {guardar.isError && <p className="text-sm text-status-danger">{guardar.error instanceof ApiError ? guardar.error.message : "No se pudo guardar."}</p>}
        <button type="submit" disabled={guardar.isPending || falta} className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm">Guardar</button>
      </form>
    </SideDrawer>
  );
}
