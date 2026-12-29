"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ArchivoVinculado } from "@/components/ui/ArchivoVinculado";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { MoneyInput } from "@/components/ui/MoneyInput";
import { formatFecha, formatMoneda } from "@/lib/format";
import {
  fetchPendientesCobro,
  leerCertificadoRetencion,
  registrarCertificadoRetencion,
  type CertificadoLeido,
} from "@/services/ventasHaciendaApi";

const inputCls = "mt-1 block w-full rounded-sm border border-border bg-surface px-3 py-2 text-sm";
const btnPrimario = "inline-flex h-8 items-center rounded-md bg-accion px-3 text-sm font-medium text-white hover:bg-accion-hover disabled:opacity-50";
const btnSecundario = "rounded-sm border border-border px-3 py-1.5 text-sm hover:bg-surface-sunken disabled:opacity-50";
const TIPOS = ["Cert. Retencion Ganancias", "Cert. Retencion IIBB"];
const clave = (t: string, id: number) => `${t}|${id}`;

/** Carga un certificado de retención recibido de un cliente y lo aplica a sus documentos pendientes de cobro. */
export function CargaCertificadoRetencion({ onListo }: { onListo: () => void }) {
  const cache = useQueryClient();
  const [ruta, setRuta] = useState("");
  const [leido, setLeido] = useState<CertificadoLeido | null>(null);
  const [fecha, setFecha] = useState("");
  const [numero, setNumero] = useState("");
  const [documento, setDocumento] = useState(TIPOS[0]);
  const [importe, setImporte] = useState(0);
  const [contacto, setContacto] = useState<{ id: number | null; nombre: string | null }>({ id: null, nombre: null });
  const [aplicar, setAplicar] = useState<Record<string, number>>({});

  const pendientes = useQuery({
    queryKey: ["retenciones-pendientes-cobro", contacto.id],
    queryFn: () => fetchPendientesCobro(contacto.id!),
    enabled: contacto.id != null,
  });

  const leer = useMutation({
    mutationFn: () => leerCertificadoRetencion(ruta),
    onSuccess: (d) => {
      setLeido(d);
      setFecha(d.fecha ?? "");
      setNumero(d.numero);
      setDocumento(TIPOS.includes(d.documento) ? d.documento : TIPOS[0]);
      setImporte(d.importe);
      setContacto({ id: d.idContacto, nombre: d.contacto });
      setAplicar(Object.fromEntries(d.sugeridas.map((s) => [clave(s.tipoDocumento, s.idDocumento), s.importeAplicar ?? 0])));
    },
  });

  const aplicaciones = Object.entries(aplicar)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => {
      const [tipoDocumento, id] = k.split("|");
      return { tipoDocumento, idDocumento: Number(id), importe: v };
    });
  const aplicado = Math.round(aplicaciones.reduce((s, a) => s + a.importe, 0) * 100) / 100;
  const sinAplicar = Math.round((importe - aplicado) * 100) / 100;

  const guardar = useMutation({
    mutationFn: () =>
      registrarCertificadoRetencion({ fecha, idContacto: contacto.id!, documento, numero, importe, imagen: ruta || null, comprobanteOrigen: leido?.comprobanteOrigen ?? null, aplicaciones }),
    onSuccess: () => {
      cache.invalidateQueries({ queryKey: ["ventas-hacienda-retenciones"] });
      cache.invalidateQueries({ queryKey: ["retenciones-pendientes-cobro"] });
      cache.invalidateQueries({ queryKey: ["pastaje"] });
      onListo();
    },
  });

  const esIva = leido?.documento === "Cert. Retencion IVA";
  const deGranos = leido?.ventaGranos ?? null;
  const listo = !esIva && !deGranos && fecha && numero && importe > 0 && contacto.id != null && sinAplicar >= -0.005 && !leido?.yaCargado;

  return (
    <div className="space-y-3 text-sm">
      <div>
        <ArchivoVinculado label="PDF del certificado" value={ruta} onChange={(r) => { setRuta(r); setLeido(null); }} inputClassName={inputCls} />
        <button className={`${btnSecundario} mt-2`} disabled={!ruta || leer.isPending} onClick={() => leer.mutate()}>
          {leer.isPending ? "Leyendo…" : "Leer PDF"}
        </button>
        {leer.error && <p role="alert" className="mt-1 text-status-danger">{(leer.error as Error).message}</p>}
      </div>

      {leido && leido.certificadosEnPdf > 1 && (
        <p className="text-status-warning">
          Este PDF trae {leido.certificadosEnPdf} certificados: se leyó el primero. Los demás se cargan aparte, completando los datos a mano.
        </p>
      )}
      {esIva && <p role="alert" className="text-status-danger">Es un certificado de retención de IVA de granos: cargalo en la pestaña «Retenciones IVA Granos».</p>}
      {deGranos && (
        <p role="alert" className="text-status-danger">
          {deGranos.tipo === "arrendamiento"
            ? `Esta retención ya está registrada en el arrendamiento facturado el ${deGranos.coe}`
            : `Esta retención es de la liquidación de granos COE ${deGranos.coe} y ya está registrada en esa venta`}{" "}
          ({formatMoneda(deGranos.retenido)} en «{deGranos.campo}»). No hace falta cargarla.
        </p>
      )}
      {leido?.yaCargado && <p role="alert" className="text-status-danger">Este certificado ya está cargado.</p>}

      <div className="grid grid-cols-2 gap-3">
        <label className="block">Fecha<input type="date" className={inputCls} value={fecha} onChange={(e) => setFecha(e.target.value)} /></label>
        <label className="block">Número<input className={inputCls} value={numero} onChange={(e) => setNumero(e.target.value)} /></label>
        <label className="block">Tipo
          <select className={inputCls} value={documento} onChange={(e) => setDocumento(e.target.value)}>
            {TIPOS.map((t) => <option key={t} value={t}>{t.replace("Cert. Retencion ", "Retención ")}</option>)}
          </select>
        </label>
        <label className="block">Importe retenido<MoneyInput aria-label="Importe retenido" moneda="Pesos" value={importe} onChange={setImporte} className={inputCls} /></label>
      </div>
      <ContactoSelect label="Cliente (agente de retención)" value={contacto.id} razonSocial={contacto.nombre}
        onChange={(id, nombre) => { setContacto({ id, nombre }); setAplicar({}); }} inputClassName={inputCls} />
      {leido && leido.base != null && (
        <p className="text-ink-secondary">Base {formatMoneda(leido.base)}{leido.comprobanteOrigen ? ` · comprobante ${leido.comprobanteOrigen}` : ""}</p>
      )}

      {contacto.id != null && (
        <div>
          <p className="font-semibold">Documentos pendientes de cobro</p>
          {pendientes.data && pendientes.data.length === 0 && <p className="text-ink-secondary">Este cliente no tiene documentos pendientes.</p>}
          {pendientes.data && pendientes.data.length > 0 && (
            <table className="mt-1 w-full">
              <thead><tr className="text-left text-ink-secondary"><th /><th>Documento</th><th>Fecha</th><th className="text-right">Saldo</th><th className="text-right">Aplicar</th></tr></thead>
              <tbody>
                {pendientes.data.map((d) => {
                  const k = clave(d.tipoDocumento, d.idDocumento);
                  const marcado = k in aplicar;
                  return (
                    <tr key={k} className="border-t border-border">
                      <td><input type="checkbox" aria-label={`Aplicar a ${d.numeroDocumento}`} checked={marcado}
                        onChange={(e) => setAplicar((a) => {
                          const n = { ...a };
                          if (e.target.checked) n[k] = Math.max(0, Math.min(d.saldoPendiente + 0.01, Math.max(sinAplicar, 0)));
                          else delete n[k];
                          return n;
                        })} /></td>
                      <td>{d.tipoDocumento} {d.numeroDocumento}</td>
                      <td>{d.fecha ? formatFecha(d.fecha) : "—"}</td>
                      <td className="text-right">{formatMoneda(d.saldoPendiente)}</td>
                      <td className="w-40">{marcado && <MoneyInput aria-label={`Importe a aplicar ${d.numeroDocumento}`} moneda="Pesos" value={aplicar[k]}
                        onChange={(v) => setAplicar((a) => ({ ...a, [k]: v }))} className="w-full rounded-sm border border-border px-2 py-1 text-right" />}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          <p className="mt-2">Aplicado {formatMoneda(aplicado)} · Sin aplicar <span className={sinAplicar < -0.005 ? "text-status-danger" : ""}>{formatMoneda(sinAplicar)}</span></p>
        </div>
      )}

      {guardar.error && <p role="alert" className="text-status-danger">{(guardar.error as Error).message}</p>}
      <button className={btnPrimario} disabled={!listo || guardar.isPending} onClick={() => guardar.mutate()}>
        {guardar.isPending ? "Guardando…" : "Guardar"}
      </button>
    </div>
  );
}
