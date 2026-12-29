"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { CompraForm } from "@/components/compras/CompraForm";
import { compraDetalleAInput } from "@/components/compras/compraDetalleAInput";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatFecha, formatMoneda } from "@/lib/format";
import { fetchCompraDetalle, urlDocumentoLocal } from "@/services/comprasApi";
import { descartarNuevo, yaCargadoNuevo, ETIQUETA_MODULO, getNuevos, getPrefillCompra, marcarNuevoRevisado, moverNuevo, type DocumentoNuevo, type ModuloAviso, type PrefillCompraDocumento } from "@/services/documentosNuevosApi";

const ID_CONTACTO_FIDEICOMISO_LA_ESPERANZA = 562;

const TIPO_LEIDO: Record<string, "Factura" | "Nota de Crédito" | "Nota de Débito"> = {
  factura: "Factura", nota_credito: "Nota de Crédito", nota_debito: "Nota de Débito",
};
const TIPO_TEXTO: Record<string, string> = {
  factura: "Factura", nota_credito: "Nota de crédito", nota_debito: "Nota de débito", otro: "Documento sin clasificar",
};

/** Compra ya cargada sola: se revisa en el mismo formulario de edición. */
function EdicionCargada({ d, alGuardar }: { d: DocumentoNuevo; alGuardar: () => void }) {
  const idCompra = d.idRegistro as number;
  const q = useQuery({ queryKey: ["compra-detalle-edicion", idCompra], queryFn: () => fetchCompraDetalle(idCompra) });
  if (q.isLoading) return <LoadingState />;
  if (q.isError || !q.data) return <ErrorState message="No se pudo abrir la compra." onRetry={() => q.refetch()} />;
  return (
    <CompraForm mode="edicion" idCompra={idCompra} initial={compraDetalleAInput(q.data, idCompra)}
      proveedorNombreInicial={q.data.proveedor?.razonSocial ?? null} alGuardar={alGuardar} />
  );
}

function AltaPendiente({ d, fiscal, errorLectura, alGuardar }: {
  d: DocumentoNuevo;
  fiscal?: PrefillCompraDocumento;
  errorLectura: boolean;
  alGuardar: () => void;
}) {
  return (
    <>
      {fiscal && (
        <p className="text-sm text-ink-secondary">
          Total de la factura {formatMoneda(fiscal.total, fiscal.moneda)}.{" "}
          {fiscal.origenReparto ?? "Revisá la imputación de los renglones antes de guardar."}
        </p>
      )}
      {(errorLectura || (!fiscal && !d.contacto)) && (
        <p className="rounded-sm bg-status-warning-bg px-2 py-1 text-xs text-status-warning">
          Revisá los datos con el archivo y completá el formulario para cargar la compra.
        </p>
      )}
      <CompraForm mode="alta" alGuardar={alGuardar} prefill={{
        idContacto: d.idContacto,
        proveedorNombre: d.contacto,
        fecha: d.fecha ?? undefined,
        numeroDocumento: d.contacto ? d.numero ?? undefined : undefined,
        importe: d.total != null ? Math.abs(d.total) : undefined,
        documentoOriginal: d.ruta,
        tipoDocumento: TIPO_LEIDO[d.tipo ?? ""],
        fiscal,
      }} />
    </>
  );
}

/** Revisión de Compras nuevas (043) en el formulario de carga: lo cargado solo se abre en edición y lo que
 * falta cargar se abre como alta con los datos leídos y el archivo ya puesto. Guardar lo marca como revisado. */
export function RevisionComprasEnFormulario() {
  const { usuario } = useAuth();
  const qc = useQueryClient();
  const [abierto, setAbierto] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["documentos-nuevos", "lista", "compras"], queryFn: () => getNuevos("compras") });
  const revisar = useMutation({
    mutationFn: (id: number) => marcarNuevoRevisado(id),
    onSuccess: () => { setAbierto(null); qc.invalidateQueries({ queryKey: ["documentos-nuevos"] }); },
  });
  const listo = () => { setAbierto(null); qc.invalidateQueries({ queryKey: ["documentos-nuevos"] }); };
  const descartar = useMutation({
    mutationFn: ({ id, motivo }: { id: number; motivo: string }) => descartarNuevo(id, motivo), onSuccess: listo,
  });
  const mover = useMutation({
    mutationFn: ({ id, modulo }: { id: number; modulo: ModuloAviso }) => moverNuevo(id, modulo), onSuccess: listo,
  });
  const yaCargada = useMutation({ mutationFn: (id: number) => yaCargadoNuevo(id), onSuccess: listo });
  const items = q.data?.items ?? [];
  const d = items.find((x) => x.idDocumentoNuevo === abierto) ?? items[0];
  const admin = usuario?.rol === "Administrador";
  const prefill = useQuery({
    queryKey: ["documentos-nuevos", "prefill-compra", d?.idDocumentoNuevo],
    queryFn: () => getPrefillCompra(d.idDocumentoNuevo),
    enabled: Boolean(admin && d && d.idRegistro == null &&
      (d.idContacto == null || d.idContacto === ID_CONTACTO_FIDEICOMISO_LA_ESPERANZA)),
    retry: false,
    staleTime: Infinity,
  });
  const fiscal = admin ? prefill.data ?? undefined : undefined;
  if (q.isError) return <p className="text-sm text-status-danger">No se pudieron leer las compras nuevas: {q.error.message}</p>;
  if (q.isLoading) return <LoadingState />;
  if (!d) return <p className="text-sm text-ink-secondary">No hay compras nuevas para revisar.</p>;

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">Compras nuevas para revisar ({q.data?.total ?? items.length})</h2>
        <p className="text-xs text-ink-secondary">Revisá contacto, imputación e importes y guardá: queda revisada.</p>
      </div>
      <div className="flex flex-wrap gap-1">
        {items.map((x) => (
          <button key={x.idDocumentoNuevo} type="button" onClick={() => setAbierto(x.idDocumentoNuevo)}
            className={`rounded-sm border px-2 py-0.5 text-xs ${x.idDocumentoNuevo === d.idDocumentoNuevo
              ? "border-border bg-surface text-ink-primary ring-1 ring-border" : "border-border text-ink-secondary"}`}>
            {x.contacto ?? "Sin emisor"} · {TIPO_TEXTO[x.tipo ?? ""] ?? "Documento"} {x.fecha ? formatFecha(x.fecha) : ""}
            {x.idRegistro ? "" : " · a cargar"}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span>
          <strong>{d.contacto ?? "Emisor sin identificar"}</strong> {TIPO_TEXTO[d.tipo ?? ""] ?? "Documento"} {d.numero ?? ""}
          {d.total != null && ` · ${formatMoneda(d.total, "Pesos")}`}
        </span>
        {d.ruta && <a href={urlDocumentoLocal(d.ruta)} target="_blank" rel="noreferrer" className="text-finance hover:underline">
          Ver archivo
        </a>}
        {d.motivo && !fiscal && !prefill.isLoading && <span className="text-xs text-status-warning">{d.motivo}</span>}
        {admin && d.idRegistro != null && (
          <button type="button" disabled={revisar.isPending} onClick={() => revisar.mutate(d.idDocumentoNuevo)}
            title="Marcarla como revisada sin cambios"
            className="ml-auto rounded-md border border-border px-3 py-1 text-xs disabled:opacity-40">
            Está bien, revisada
          </button>
        )}
        {admin && d.idRegistro == null && (
          <span className="ml-auto flex items-center gap-2">
            <select value="" disabled={mover.isPending} aria-label="Pasar a otro módulo"
              onChange={(e) => e.target.value && mover.mutate({ id: d.idDocumentoNuevo, modulo: e.target.value as ModuloAviso })}
              className="rounded-md border border-border px-2 py-1 text-xs">
              <option value="">Es de otro módulo…</option>
              {(["cuentas_corrientes", "pagos", "impuestos", "ventas", "granos", "tesoreria"] as ModuloAviso[]).map((m) => (
                <option key={m} value={m}>{ETIQUETA_MODULO[m]}</option>
              ))}
            </select>
            <button type="button" disabled={yaCargada.isPending} onClick={() => yaCargada.mutate(d.idDocumentoNuevo)}
              title="La compra ya está cargada: el aviso sale de la lista"
              className="rounded-md border border-border px-3 py-1 text-xs disabled:opacity-40">
              Ya está cargada
            </button>
            <button type="button" disabled={descartar.isPending}
              onClick={() => {
                const motivo = window.prompt("¿Por qué no es una compra? (ej.: es un resumen de cuenta)");
                if (motivo && motivo.trim().length >= 3) descartar.mutate({ id: d.idDocumentoNuevo, motivo });
              }}
              className="rounded-md border border-border px-3 py-1 text-xs disabled:opacity-40">
              No es una compra
            </button>
          </span>
        )}
        {(descartar.isError || mover.isError || yaCargada.isError) && (
          <span className="text-xs text-status-danger">{(descartar.error ?? mover.error ?? yaCargada.error)?.message}</span>
        )}
      </div>
      {d.idRegistro ? (
        <EdicionCargada key={d.idDocumentoNuevo} d={d} alGuardar={() => revisar.mutate(d.idDocumentoNuevo)} />
      ) : prefill.isLoading ? <LoadingState /> : (
        <AltaPendiente key={d.idDocumentoNuevo} d={d} fiscal={fiscal} errorLectura={prefill.isError}
          alGuardar={() => revisar.mutate(d.idDocumentoNuevo)} />
      )}
    </section>
  );
}
