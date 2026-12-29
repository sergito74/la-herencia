"use client";

import { NotaLinea } from "@/components/ui/NotaLinea";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { ArchivoVinculado } from "@/components/ui/ArchivoVinculado";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { NumberInput } from "@/components/ui/NumberInput";
import {
  actualizarContrato,
  categoriasHacienda,
  crearContrato,
  traspasablesCliente,
  type ContratoFicha,
  type Tarifa,
  type TipoTarifa,
} from "@/services/pastajeApi";

import { formatFecha } from "@/lib/format";

import { btnPrimario, btnSecundario, inputCls, tarifaTexto } from "./comunes";

const CLAUSULAS_DEFECTO = {
  clausulaInfraestructura:
    "El titular del campo mantiene en buenas condiciones alambrados, aguadas y molinos para contener la hacienda y asegurar el agua.",
  clausulaSanidad: "Los tratamientos veterinarios y el plan sanitario están a cargo del dueño de la hacienda.",
  clausulaMortandad: "El dueño de la hacienda asume los riesgos de mortandad por causas naturales.",
};

interface TarifaEdit {
  idTipoHacienda: number;
  tipoTarifa: TipoTarifa;
  valor: number | null;
  vigenteDesde: string;
  cabezas: number | null;
  idDetalleVenta?: number | null;
}

/** Alta (sin `contrato`) o edición de un contrato vigente. Las tarifas existentes no se editan: se agregan nuevas con vigencia. */
export function ContratoForm({ contrato, onListo }: { contrato?: ContratoFicha; onListo: (c: ContratoFicha) => void }) {
  const cache = useQueryClient();
  const cats = useQuery({ queryKey: ["pastaje-categorias"], queryFn: categoriasHacienda, staleTime: Infinity });
  const [cliente, setCliente] = useState<number | null>(contrato?.idContacto ?? null);
  const [razon, setRazon] = useState<string | null>(contrato?.cliente ?? null);
  const [inicio, setInicio] = useState(contrato?.fechaInicio ?? "");
  const [fin, setFin] = useState(contrato?.fechaFin ?? "");
  const [carpeta, setCarpeta] = useState(contrato?.carpetaDocumentos ?? "");
  const [archivo, setArchivo] = useState(contrato?.archivoContrato ?? "");
  const [cl, setCl] = useState({
    clausulaInfraestructura: contrato?.clausulaInfraestructura ?? CLAUSULAS_DEFECTO.clausulaInfraestructura,
    clausulaSanidad: contrato?.clausulaSanidad ?? CLAUSULAS_DEFECTO.clausulaSanidad,
    clausulaMortandad: contrato?.clausulaMortandad ?? CLAUSULAS_DEFECTO.clausulaMortandad,
    otrasClausulas: contrato?.otrasClausulas ?? "",
  });
  const [tarifas, setTarifas] = useState<TarifaEdit[]>(contrato ? [] : [{ idTipoHacienda: 3, tipoTarifa: "kg_novillo", valor: 5, vigenteDesde: "", cabezas: null }]);
  const tras = useQuery({ queryKey: ["pastaje", "traspasables", cliente], queryFn: () => traspasablesCliente(cliente!), enabled: !contrato && !!cliente });
  const primero = useRef<HTMLDivElement>(null);
  useEffect(() => primero.current?.querySelector("input")?.focus(), []);

  const guardar = useMutation({
    mutationFn: () => {
      const base = {
        idContacto: cliente!,
        fechaInicio: inicio,
        fechaFin: fin || null,
        carpetaDocumentos: carpeta || null,
        archivoContrato: archivo || null,
        ...cl,
        otrasClausulas: cl.otrasClausulas || null,
      };
      const ts: Tarifa[] = tarifas.map((t) => ({
        idTipoHacienda: t.idTipoHacienda,
        tipoTarifa: t.tipoTarifa,
        valor: String(t.valor ?? 0),
        vigenteDesde: t.vigenteDesde || (contrato ? null : inicio),
        cabezas: contrato ? null : t.cabezas,
        idDetalleVenta: contrato ? null : t.idDetalleVenta ?? null,
      }));
      return contrato
        ? actualizarContrato(contrato.id, { ...base, tarifasNuevas: ts, version: contrato.version })
        : crearContrato({ ...base, tarifas: ts });
    },
    onSuccess: (c) => {
      cache.invalidateQueries({ queryKey: ["pastaje"] });
      onListo(c);
    },
  });

  const valido = cliente && inicio && (contrato || (tarifas.length > 0 && tarifas.every((t) => (t.cabezas ?? 0) > 0))) && tarifas.every((t) => (t.valor ?? 0) > 0 && (!contrato || t.vigenteDesde));

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        guardar.mutate();
      }}
    >
      <div ref={primero}>
        <ContactoSelect
          label="Cliente (dueño de la hacienda)"
          value={cliente}
          razonSocial={razon}
          tipoContacto={["Comprador", "Multiple", "Proveedor", "Consignatario"]}
          onChange={(id, nombre) => {
            setCliente(id);
            setRazon(nombre);
          }}
        />
        <p className="mt-1 text-xs text-ink-secondary">Si el cliente no existe, dalo de alta primero en Contactos.</p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-sm">
          Inicio
          <input type="date" className={inputCls} required value={inicio} onChange={(e) => setInicio(e.target.value)} />
        </label>
        <label className="text-sm">
          Fin (opcional)
          <input type="date" className={inputCls} value={fin} onChange={(e) => setFin(e.target.value)} />
        </label>
      </div>
      <p className="text-sm text-ink-secondary">Establecimiento La Herencia · mes vencido · contado · IVA 21%.</p>

      <fieldset className="space-y-2 rounded-sm border border-border p-3">
        <legend className="px-1 text-sm font-semibold">{contrato ? "Cambiar tarifa desde una fecha" : "Hacienda que ingresa"}</legend>
        {contrato?.tarifas.map((t) => (
          <p key={t.id} className="text-sm">
            {cats.data?.find((c) => c.id === t.idTipoHacienda)?.nombre ?? t.idTipoHacienda}: {tarifaTexto(t)} desde {formatFecha(t.vigenteDesde)}
          </p>
        ))}
        {tarifas.map((t, i) => (
          <div key={i} className={`grid items-end gap-2 ${contrato ? "grid-cols-[1fr_1fr_7rem_auto]" : "grid-cols-[1fr_6rem_1fr_6rem_auto]"}`}>
            <label className="text-sm">
              Categoría
              <select
                className={inputCls}
                value={t.idTipoHacienda}
                onChange={(e) => setTarifas((p) => p.map((x, k) => (k === i ? { ...x, idTipoHacienda: Number(e.target.value) } : x)))}
              >
                {cats.data?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre}
                  </option>
                ))}
              </select>
            </label>
            {!contrato && (
              <label className="text-sm">
                Cabezas
                <NumberInput className={inputCls} value={t.cabezas} maxDecimales={0} onChange={(v) => setTarifas((p) => p.map((x, k) => (k === i ? { ...x, cabezas: v } : x)))} />
              </label>
            )}
            <label className="text-sm">
              Tarifa
              <select
                className={inputCls}
                value={t.tipoTarifa}
                onChange={(e) => setTarifas((p) => p.map((x, k) => (k === i ? { ...x, tipoTarifa: e.target.value as TipoTarifa } : x)))}
              >
                <option value="kg_novillo">kg de novillo / cab / mes (INMAG)</option>
                <option value="fijo_ars">$ fijo / cab / mes</option>
                <option value="fijo_usd">us$ fijo / cab / mes</option>
              </select>
            </label>
            <label className="text-sm">
              Valor
              <NumberInput className={inputCls} value={t.valor} maxDecimales={4} onChange={(v) => setTarifas((p) => p.map((x, k) => (k === i ? { ...x, valor: v } : x)))} />
            </label>
            <button type="button" className={btnSecundario} onClick={() => setTarifas((p) => p.filter((_, k) => k !== i))} aria-label="Quitar tarifa">
              Quitar
            </button>
            {!contrato && !!tras.data?.length && (
              <label className="col-span-5 text-sm">
                Cambio de dueño (la hacienda ya estaba en el campo)
                <select
                  className={inputCls}
                  value={t.idDetalleVenta ?? ""}
                  onChange={(e) => {
                    const r = tras.data?.find((x) => x.idDetalleVenta === Number(e.target.value));
                    setTarifas((p) => p.map((x, k) => (k === i ? { ...x, idDetalleVenta: r?.idDetalleVenta ?? null, ...(r ? { idTipoHacienda: r.idTipoHacienda, cabezas: r.cabezas } : {}) } : x)));
                    if (r && !inicio) setInicio(r.fecha);
                  }}
                >
                  <option value="">No, llega al campo</option>
                  {tras.data.map((r) => (
                    <option key={r.idDetalleVenta} value={r.idDetalleVenta}>
                      {formatFecha(r.fecha)} · {r.cabezas} {r.categoria} · comprobante {r.documento} de {r.vendedor}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {contrato && (
              <label className="col-span-4 text-sm">
                Rige desde
                <input type="date" className={inputCls} required value={t.vigenteDesde} onChange={(e) => setTarifas((p) => p.map((x, k) => (k === i ? { ...x, vigenteDesde: e.target.value } : x)))} />
              </label>
            )}
          </div>
        ))}
        <button type="button" className="text-sm underline" onClick={() => setTarifas((p) => [...p, { idTipoHacienda: 3, tipoTarifa: "kg_novillo", valor: 5, vigenteDesde: "", cabezas: null }])}>
          + Agregar categoría
        </button>
        {!contrato && <NotaLinea>{"Las cabezas entran el día de inicio. Lo que se sume después se carga con «Sumar hacienda»."}</NotaLinea>}
      </fieldset>

      <details className="rounded-sm border border-border p-3" open={!!contrato}>
        <summary className="cursor-pointer text-sm font-semibold">Cláusulas, contrato escrito y carpeta (opcional)</summary>
        <div className="mt-3 space-y-3">

      {(
        [
          ["clausulaInfraestructura", "Infraestructura (alambrados, aguadas, molinos)"],
          ["clausulaSanidad", "Sanidad"],
          ["clausulaMortandad", "Mortandad y riesgos"],
          ["otrasClausulas", "Otras cláusulas"],
        ] as const
      ).map(([k, label]) => (
        <label key={k} className="block text-sm">
          {label}
          <textarea className={inputCls} rows={2} value={cl[k]} onChange={(e) => setCl((p) => ({ ...p, [k]: e.target.value }))} />
        </label>
      ))}
      <ArchivoVinculado label="Contrato escrito (PDF, opcional)" value={archivo} onChange={setArchivo} inputClassName={inputCls} />
      <label className="block text-sm">
        Carpeta donde se guardan las liquidaciones
        <input className={inputCls} value={carpeta} placeholder="Por defecto: Documents\La Herencia\Ganaderia\Pastaje - La Herencia" onChange={(e) => setCarpeta(e.target.value)} />
      </label>
        </div>
      </details>

      {guardar.error && (
        <p role="alert" className="text-sm text-status-danger">
          {(guardar.error as Error).message}
        </p>
      )}
      <button className={btnPrimario} disabled={!valido || guardar.isPending}>
        {guardar.isPending ? "Guardando…" : contrato ? "Guardar cambios" : "Crear contrato"}
      </button>
    </form>
  );
}
