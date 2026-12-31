"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/Button";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { PageHeader } from "@/components/ui/PageHeader";
import { Segmentos } from "@/components/ui/Segmentos";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatCantidad } from "@/lib/format";
import {
  desvincularTelefono, fetchTelefonosWhatsapp, vincularTelefonos,
  type PendienteTelefono, type VinculoTelefono,
} from "@/services/whatsappApi";

/** 5492314411234 → +54 9 2314 41-1234 (celulares argentinos); el resto tal cual. */
function formatTelefono(t: string): string {
  if (t.length === 13 && t.startsWith("549")) {
    const n = t.slice(3);
    const area = n.startsWith("11") ? 2 : 4;
    const resto = n.slice(area);
    return `+54 9 ${n.slice(0, area)} ${resto.slice(0, resto.length - 4)}-${resto.slice(-4)}`;
  }
  return t;
}

type Vista = "propuestas" | "sin" | "vinculados";

export default function TelefonosContactosPage() {
  const qc = useQueryClient();
  const datos = useQuery({ queryKey: ["whatsapp-telefonos"], queryFn: fetchTelefonosWhatsapp });
  const [vista, setVista] = useState<Vista>("propuestas");
  const [filtro, setFiltro] = useState("");
  // nombre de la agenda → contacto elegido (null = no vincular)
  const [eleccion, setEleccion] = useState<Record<string, { id: number; rs: string } | null>>({});

  const pendientes = useMemo(() => datos.data?.pendientes ?? [], [datos.data]);
  const conPropuesta = useMemo(() => pendientes.filter((p) => p.candidatos.length > 0), [pendientes]);
  const sinPropuesta = useMemo(() => pendientes.filter((p) => p.candidatos.length === 0), [pendientes]);

  // Propuesta inicial: se tilda solo la coincidencia fuerte y única.
  useEffect(() => {
    const inicial: Record<string, { id: number; rs: string } | null> = {};
    for (const p of conPropuesta) {
      const fuertes = p.candidatos.filter((c) => c.fuerte);
      inicial[p.nombre] = fuertes.length === 1 ? { id: fuertes[0].idContacto, rs: fuertes[0].razonSocial } : null;
    }
    setEleccion(inicial);
  }, [conPropuesta]);

  const refrescar = () => qc.invalidateQueries({ queryKey: ["whatsapp-telefonos"] });
  const vincular = useMutation({ mutationFn: vincularTelefonos, onSuccess: refrescar });
  const quitar = useMutation({ mutationFn: desvincularTelefono, onSuccess: refrescar });

  const elegidos: VinculoTelefono[] = Object.entries(eleccion)
    .filter(([, c]) => c != null)
    .map(([nombre, c]) => ({
      idContacto: c!.id, nombreAgenda: nombre,
      telefonos: pendientes.find((p) => p.nombre === nombre)?.telefonos ?? [],
    }));

  const texto = filtro.trim().toLowerCase();
  const coincide = (p: PendienteTelefono) => !texto || p.nombre.toLowerCase().includes(texto) || p.telefonos.some((t) => t.includes(texto));
  const vinculados = (datos.data?.vinculados ?? []).filter((v) =>
    !texto || v.razonSocial.toLowerCase().includes(texto) || (v.nombreAgenda ?? "").toLowerCase().includes(texto) || v.telefono.includes(texto));

  return (
    <main className="mx-auto max-w-none px-4 py-2">
      <PageHeader titulo="Teléfonos de los contactos"
        ayuda="Vincula los teléfonos de la agenda de tu celular con los contactos del sistema. Así los chats de WhatsApp se reconocen como proveedores, compradores o empleados.">
        <Link href="/whatsapp" className="text-sm text-finance hover:underline">← WhatsApp</Link>
      </PageHeader>

      {datos.isLoading ? <LoadingState /> : datos.isError ? <ErrorState message="No se pudo leer la agenda." onRetry={() => datos.refetch()} /> : (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <Segmentos etiqueta="Ver" valor={vista} onChange={setVista} opciones={[
              { id: "propuestas", label: `Propuestas (${formatCantidad(conPropuesta.length)})` },
              { id: "sin", label: `Sin propuesta (${formatCantidad(sinPropuesta.length)})` },
              { id: "vinculados", label: `Vinculados (${formatCantidad(datos.data?.vinculados.length ?? 0)})` },
            ]} />
            <input value={filtro} onChange={(e) => setFiltro(e.target.value)} placeholder="Buscar nombre o número…"
              aria-label="Buscar nombre o número" className="h-8 w-64 rounded border border-border px-2 text-sm" />
            {vista === "propuestas" && (
              <Button variant="primary" size="sm" disabled={elegidos.length === 0 || vincular.isPending}
                onClick={() => vincular.mutate(elegidos)}>
                {vincular.isPending ? "Vinculando…" : `Vincular los tildados (${formatCantidad(elegidos.length)})`}
              </Button>
            )}
          </div>
          {vincular.isError && <p className="mb-2 text-sm text-status-danger">No se pudo vincular. Probá de nuevo.</p>}

          {vista === "propuestas" && (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-ink-secondary">
                <tr><th className="w-8 py-1" /><th>En la agenda</th><th>Teléfonos</th><th>Contacto del sistema</th></tr>
              </thead>
              <tbody>
                {conPropuesta.filter(coincide).map((p) => {
                  const sel = eleccion[p.nombre];
                  return (
                    <tr key={p.nombre} className="border-t border-border align-top">
                      <td className="py-1.5">
                        <input type="checkbox" aria-label={`Vincular ${p.nombre}`} checked={sel != null}
                          onChange={(e) => setEleccion({ ...eleccion, [p.nombre]: e.target.checked
                            ? { id: p.candidatos[0].idContacto, rs: p.candidatos[0].razonSocial } : null })} />
                      </td>
                      <td className="py-1.5 pr-3">{p.nombre}</td>
                      <td className="whitespace-nowrap py-1.5 pr-3 tabular-nums">{p.telefonos.map(formatTelefono).join(" · ")}</td>
                      <td className="py-1.5">
                        <div className="flex flex-col gap-0.5">
                          {p.candidatos.map((c) => (
                            <label key={c.idContacto} className="flex items-center gap-1.5">
                              <input type="radio" name={`c-${p.nombre}`} checked={sel?.id === c.idContacto}
                                onChange={() => setEleccion({ ...eleccion, [p.nombre]: { id: c.idContacto, rs: c.razonSocial } })} />
                              <span>{c.razonSocial}</span>
                              <span className="text-xs text-ink-secondary">{c.tipo}{c.fuerte ? "" : " · coincide una palabra"}</span>
                            </label>
                          ))}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}

          {vista === "sin" && (
            <>
              <p className="mb-2 text-xs text-ink-secondary">Ningún contacto del sistema se parece a estos nombres. La mayoría son contactos personales; vinculá solo los que correspondan.</p>
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-ink-secondary">
                  <tr><th className="py-1">En la agenda</th><th>Teléfonos</th><th className="w-96">Contacto del sistema</th></tr>
                </thead>
                <tbody>
                  {sinPropuesta.filter(coincide).slice(0, 200).map((p) => (
                    <tr key={p.nombre} className="border-t border-border">
                      <td className="py-1 pr-3">{p.nombre}</td>
                      <td className="whitespace-nowrap py-1 pr-3 tabular-nums">{p.telefonos.map(formatTelefono).join(" · ")}</td>
                      <td className="py-1">
                        <ContactoSelect value={null} ariaLabel={`Contacto para ${p.nombre}`} inputClassName="h-7 text-sm"
                          onChange={(id) => { if (id != null) vincular.mutate([{ idContacto: id, nombreAgenda: p.nombre, telefonos: p.telefonos }]); }} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}

          {vista === "vinculados" && (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-ink-secondary">
                <tr><th className="py-1">Contacto</th><th>Teléfono</th><th>En la agenda</th><th /></tr>
              </thead>
              <tbody>
                {vinculados.map((v) => (
                  <tr key={v.idContactoTelefono} className="border-t border-border">
                    <td className="py-1 pr-3">{v.razonSocial}</td>
                    <td className="whitespace-nowrap py-1 pr-3 tabular-nums">{formatTelefono(v.telefono)}</td>
                    <td className="py-1 pr-3">{v.nombreAgenda}</td>
                    <td className="py-1 text-right">
                      <Button size="sm" disabled={quitar.isPending} onClick={() => quitar.mutate(v.idContactoTelefono)}>Quitar</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </main>
  );
}
