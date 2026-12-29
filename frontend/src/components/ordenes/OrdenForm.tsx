"use client";

import { Button } from "@/components/ui/Button";
import { campoClass, FormSection } from "@/components/ui/FormSection";
import { BarraGuardar } from "@/components/ui/PageHeader";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { InsumoConStockSelect } from "@/components/ordenes/InsumoConStockSelect";
import { ApiError } from "@/services/apiClient";
import { fetchOpcionesBajas } from "@/services/remitosApi";
import {
  crearOrden,
  editarOrden,
  fetchCatalogosOrdenes,
  type OrdenDetalle,
  type OrdenIn,
  type RenglonInsumoIn,
} from "@/services/ordenesApi";
import { DistribucionLotesPanel } from "@/components/ordenes/DistribucionLotesPanel";
import {
  CultivoCampaniaLotesSelector,
  lotesBaseDeGrupos,
  type GrupoCultivoCampania,
} from "@/components/ordenes/CultivoCampaniaLotesSelector";
import { formatCantidad } from "@/lib/format";
import { repartirTotal } from "@/lib/repartoInsumo";
import { NumberInput } from "@/components/ui/NumberInput";
import { CultivoChip } from "@/components/cultivos/CultivoChip";

type Renglon = { idProducto: number | null; producto: string; unidad: string; cantidadTotal: number; distribuciones: RenglonInsumoIn["distribuciones"] };

/** Agrega/quita filas de `distribuciones` para que coincidan exactamente con
 * los lotes incluidos en la selección de Cultivo/Campaña de la orden, sin
 * perder la dosis/ha ya cargada en los lotes que siguen incluidos. */
function sincronizarDistribuciones(actuales: RenglonInsumoIn["distribuciones"], base: ReturnType<typeof lotesBaseDeGrupos>): RenglonInsumoIn["distribuciones"] {
  return base.map((b) => {
    const existente = actuales.find((d) => d.idLote === b.idLote && d.idCultivo === b.idCultivo && d.idCampania === b.idCampania);
    return existente ?? { idLote: b.idLote, idCultivo: b.idCultivo, idCampania: b.idCampania, dosisHa: 0, superficie: b.superficie, aplicar: true };
  });
}

/** Reconstruye los grupos Cultivo/Campaña de una orden existente a partir de
 * sus distribuciones ya guardadas, agregando también los lotes que la
 * Planificación Agrícola sugiere hoy para ese mismo Cultivo/Campaña (por si el
 * plan cambió desde que se cargó la orden) — nada de lo ya guardado desaparece. */
function gruposDesdeOrden(orden: OrdenDetalle, planAgricola: { idLote: number; numeroLote: string | null; superficie: number | null; idCultivo: number; cultivo: string | null; idCampania: number; campania: string | null }[]): GrupoCultivoCampania[] {
  const grupos = new Map<string, GrupoCultivoCampania>();
  for (const insumo of orden.insumos) {
    for (const d of insumo.distribuciones) {
      const clave = `${d.idCultivo}-${d.idCampania}`;
      if (!grupos.has(clave)) {
        grupos.set(clave, { idCultivo: d.idCultivo, idCampania: d.idCampania, cultivo: d.cultivo ?? "", campania: d.campania ?? "", lotes: [] });
      }
      const g = grupos.get(clave)!;
      if (!g.lotes.some((l) => l.idLote === d.idLote)) {
        const enPlan = planAgricola.some((p) => p.idLote === d.idLote && p.idCultivo === d.idCultivo && p.idCampania === d.idCampania);
        g.lotes.push({ idLote: d.idLote, numeroLote: d.lote ?? String(d.idLote), superficie: d.superficie, incluido: true, fueraDelPlan: !enPlan });
      }
    }
  }
  for (const g of grupos.values()) {
    for (const p of planAgricola) {
      if (p.idCultivo === g.idCultivo && p.idCampania === g.idCampania && !g.lotes.some((l) => l.idLote === p.idLote)) {
        g.lotes.push({ idLote: p.idLote, numeroLote: p.numeroLote ?? String(p.idLote), superficie: p.superficie ?? 0, incluido: false });
      }
    }
  }
  return [...grupos.values()];
}

/**
 * Alta/edición de una Orden de Trabajo (Historia 1): Cultivo/Campaña y sus
 * lotes primero (sugeridos por la Planificación Agrícola), después tipo de
 * labor, contratista e insumos con su dosis/ha por lote. Al guardar se
 * descuenta stock por FIFO y se emite el Formulario de Retiro (FR-008).
 */
export function OrdenForm({ orden }: { orden?: OrdenDetalle }) {
  const router = useRouter();
  const { data: catalogos } = useQuery({ queryKey: ["ordenes", "catalogos"], queryFn: fetchCatalogosOrdenes });
  const { data: opcionesBajas } = useQuery({ queryKey: ["opciones-bajas"], queryFn: fetchOpcionesBajas });

  const [fecha, setFecha] = useState(orden?.fechaPedido ?? new Date().toISOString().slice(0, 10));
  const [idTipoLabor, setIdTipoLabor] = useState<number | null>(orden?.idTipoLabor ?? null);
  const [idContratistaContacto, setIdContratistaContacto] = useState<number | null>(orden?.idContratistaContacto ?? null);
  const [observaciones, setObservaciones] = useState(orden?.observaciones ?? "");
  const [sinCultivo, setSinCultivo] = useState(orden?.idRubro != null);
  const [idRubro, setIdRubro] = useState<number | null>(orden?.idRubro ?? null);
  const [idCentroCostos, setIdCentroCostos] = useState<number | null>(orden?.idCentroCostos ?? null);
  const [grupos, setGrupos] = useState<GrupoCultivoCampania[]>([]);
  const [gruposInicializados, setGruposInicializados] = useState(false);
  // Al editar: lo que esta orden ya descontó de cada insumo (incluido el ajuste por recuento)
  // vuelve a estar disponible para ella.
  const reservadoPorProducto = new Map<number, number>();
  if (orden && orden.estado !== "Anulada") {
    for (const i of orden.insumos) {
      reservadoPorProducto.set(i.idProducto, (reservadoPorProducto.get(i.idProducto) ?? 0) + i.cantidadTotal + (i.ajusteRecuento ?? 0));
    }
  }
  const [renglones, setRenglones] = useState<Renglon[]>(
    orden?.insumos.map((i) => ({
      idProducto: i.idProducto,
      producto: i.producto ?? "",
      unidad: i.unidad,
      cantidadTotal: i.cantidadTotal,
      distribuciones: i.distribuciones.map((d) => ({
        idLote: d.idLote,
        idCultivo: d.idCultivo,
        idCampania: d.idCampania,
        dosisHa: d.dosisHa,
        superficie: d.superficie,
        aplicar: d.aplicar,
      })),
    })) ?? []
  );
  const [error, setError] = useState<string | null>(null);
  const [advertencias, setAdvertencias] = useState<string[] | null>(null);
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    if (!catalogos || gruposInicializados) return;
    if (orden) setGrupos(gruposDesdeOrden(orden, catalogos.planAgricola));
    setGruposInicializados(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalogos, gruposInicializados]);

  const lotesBase = lotesBaseDeGrupos(grupos);

  // Cada vez que cambia el set de lotes incluidos, cada renglón de insumo
  // sincroniza sus filas de dosis/ha sin perder lo ya cargado (ver arriba).
  useEffect(() => {
    if (!gruposInicializados) return;
    setRenglones((actuales) => {
      const sincronizados = actuales.map((r) => ({ ...r, distribuciones: sincronizarDistribuciones(r.distribuciones, lotesBase) }));
      const cambio = sincronizados.some((r, i) => r.distribuciones !== actuales[i].distribuciones && JSON.stringify(r.distribuciones) !== JSON.stringify(actuales[i].distribuciones));
      return cambio ? sincronizados : actuales;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(lotesBase), gruposInicializados]);

  if (!catalogos) return <p className="text-ink-secondary">Cargando catálogos…</p>;

  const agregarRenglon = () =>
    setRenglones([...renglones, { idProducto: null, producto: "", unidad: "LTS", cantidadTotal: 0, distribuciones: sincronizarDistribuciones([], lotesBase) }]);

  const quitarRenglon = (i: number) => setRenglones(renglones.filter((_, idx) => idx !== i));

  const construirDatos = (confirmar: boolean): OrdenIn => ({
    fecha,
    idTipoLabor: idTipoLabor ?? 0,
    idContratistaContacto,
    renglones: renglones.map((r) => ({ idProducto: r.idProducto ?? 0, unidad: r.unidad, cantidadTotal: r.cantidadTotal, distribuciones: r.distribuciones })),
    idRubro: sinCultivo ? idRubro : null,
    idCentroCostos: sinCultivo ? idCentroCostos : null,
    observaciones: observaciones || null,
    confirmar,
  });

  const guardar = async (confirmar = false) => {
    setError(null);
    if (!idTipoLabor) {
      setError("Elegí el tipo de labor.");
      return;
    }
    if (!sinCultivo && lotesBase.length === 0) {
      setError("Elegí al menos un Cultivo/Campaña y sus lotes.");
      return;
    }
    if (renglones.length === 0 || renglones.some((r) => !r.idProducto || r.distribuciones.length === 0)) {
      setError("Cada renglón necesita un producto y al menos un lote.");
      return;
    }
    if (renglones.some((r) => !r.cantidadTotal || r.cantidadTotal <= 0)) {
      setError("Cada renglón necesita la cantidad total a aplicar del insumo.");
      return;
    }
    setGuardando(true);
    try {
      const datos = construirDatos(confirmar);
      if (orden) {
        await editarOrden(orden.idOrden, datos);
        router.push(`/produccion/ordenes/${orden.idOrden}`);
      } else {
        const res = await crearOrden(datos);
        router.push(`/produccion/ordenes/${res.idOrden}`);
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setAdvertencias(e.message.split(/(?<=\.)\s+/));
      } else {
        setError(e instanceof Error ? e.message : "No se pudo guardar la orden.");
      }
    } finally {
      setGuardando(false);
    }
  };

  // Totales del punto 6: superficie por Cultivo/Campaña y total de cada
  // insumo, también desglosado por Cultivo/Campaña.
  const superficiePorGrupo = grupos.map((g) => ({
    clave: `${g.idCultivo}-${g.idCampania}`,
    etiqueta: `${g.cultivo} — ${g.campania}`,
    cultivo: g.cultivo,
    campania: g.campania,
    superficie: g.lotes.filter((l) => l.incluido).reduce((acc, l) => acc + l.superficie, 0),
  }));
  const superficieTotal = superficiePorGrupo.reduce((acc, g) => acc + g.superficie, 0);

  const totalesInsumos = renglones
    .filter((r) => r.idProducto)
    .map((r) => {
      const cantidadPorFila = repartirTotal(r.cantidadTotal, r.distribuciones);
      const porGrupo = superficiePorGrupo.map((g) => {
        const [gc, gca] = g.clave.split("-").map(Number);
        const total = r.distribuciones.reduce((acc, d, idx) => (d.idCultivo === gc && d.idCampania === gca ? acc + cantidadPorFila[idx] : acc), 0);
        return { etiqueta: g.etiqueta, total };
      });
      return { producto: r.producto, unidad: r.unidad, total: r.cantidadTotal, porGrupo };
    });

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_18rem]">
    <div className="space-y-3">
      <FormSection titulo="Datos de la orden">
      <div className="grid grid-cols-1 items-end gap-3 sm:grid-cols-[10rem_1fr_1.5fr_auto]">
        <label className="block text-sm">
          Fecha
          <input type="date" className={campoClass} value={fecha} onChange={(e) => setFecha(e.target.value)} />
        </label>
        <label className="block text-sm">
          Tipo de labor
          <select
            className={campoClass}
            value={idTipoLabor ?? ""}
            onChange={(e) => setIdTipoLabor(Number(e.target.value) || null)}
          >
            <option value="">Elegí…</option>
            {catalogos.tiposLabor.map((t) => (
              <option key={t.idTipoLabor} value={t.idTipoLabor}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          Contratista (opcional)
          <select
            className={campoClass}
            value={idContratistaContacto ?? ""}
            onChange={(e) => setIdContratistaContacto(Number(e.target.value) || null)}
          >
            <option value="">Maquinaria propia / sin definir</option>
            {catalogos.contratistas.map((c) => (
              <option key={c.idContratistaContacto} value={c.idContratistaContacto}>
                {c.nombre}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 pb-1.5 text-sm" title="Se imputa a Rubro y Centro de Costos, no a Cultivo/Campaña">
          <input type="checkbox" checked={sinCultivo} onChange={(e) => setSinCultivo(e.target.checked)} />
          Mantenimiento general (sin cultivo)
        </label>
      </div>
      {sinCultivo && opcionesBajas && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block text-sm">
            Rubro
            <select className={campoClass} value={idRubro ?? ""} onChange={(e) => setIdRubro(Number(e.target.value) || null)}>
              <option value="">Elegí…</option>
              {opcionesBajas.rubros.map((r) => (
                <option key={r.idRubro} value={r.idRubro}>
                  {r.rubro}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            Centro de costos
            <select className={campoClass} value={idCentroCostos ?? ""} onChange={(e) => setIdCentroCostos(Number(e.target.value) || null)}>
              <option value="">Elegí…</option>
              {opcionesBajas.centros.map((c) => (
                <option key={c.idCentro} value={c.idCentro}>
                  {c.centro}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      </FormSection>

      {!sinCultivo && (
        <FormSection titulo="Cultivo, campaña y lotes" ayuda="Elegí el cultivo y la campaña, y tildá los lotes donde se aplica.">
          <CultivoCampaniaLotesSelector
            cultivos={catalogos.cultivos}
            campanias={catalogos.campanias}
            planAgricola={catalogos.planAgricola}
            grupos={grupos}
            onChange={setGrupos}
          />
        </FormSection>
      )}

      <FormSection titulo="Insumos" ayuda="Cada insumo con la cantidad total a retirar del depósito; se reparte entre los lotes.">
        <div className="space-y-2">
          {renglones.map((r, i) => (
            <div key={i} className="rounded-md border border-border bg-surface-sunken/40 p-3">
              <div className="mb-1.5 flex flex-wrap items-center gap-3">
                <InsumoConStockSelect
                  value={r.idProducto ? { idProducto: r.idProducto, producto: r.producto } : null}
                  reservado={r.idProducto ? reservadoPorProducto.get(r.idProducto) ?? 0 : 0}
                  cantidadPedida={renglones.filter((x) => x.idProducto === r.idProducto).reduce((acc, x) => acc + (x.cantidadTotal || 0), 0)}
                  onChange={(p) => {
                    const copia = [...renglones];
                    copia[i] = { ...copia[i], idProducto: p.idProducto, producto: p.producto, unidad: p.unidadBase ?? copia[i].unidad };
                    setRenglones(copia);
                  }}
                  className="flex-1"
                />
                <label className="flex items-center gap-1 text-sm">
                  Cantidad total
                  <NumberInput
                    className="w-28 rounded border border-border px-2 py-1 text-right"
                    value={r.cantidadTotal || null}
                    onChange={(v) => {
                      const copia = [...renglones];
                      copia[i] = { ...copia[i], cantidadTotal: v ?? 0 };
                      setRenglones(copia);
                    }}
                    maxDecimales={4}
                  />
                  {r.unidad}
                </label>
                <button type="button" onClick={() => quitarRenglon(i)} title="Quitar renglón" aria-label="Quitar renglón"
                  className="flex h-7 w-7 items-center justify-center rounded text-status-danger hover:bg-status-danger-bg">
                  ✕
                </button>
              </div>
              <DistribucionLotesPanel
                grupos={grupos}
                cantidadTotal={r.cantidadTotal}
                distribuciones={r.distribuciones}
                onChange={(d) => {
                  const copia = [...renglones];
                  copia[i] = { ...copia[i], distribuciones: d };
                  setRenglones(copia);
                }}
              />
            </div>
          ))}
        </div>
        <Button size="sm" className="mt-3" onClick={agregarRenglon}>+ Agregar insumo</Button>
      </FormSection>

    </div>

    <aside className="space-y-3 lg:sticky lg:top-3">
      <FormSection titulo="Resumen de la orden">
      {superficiePorGrupo.length === 0 && totalesInsumos.length === 0 && (
        <p className="text-sm text-ink-muted">Elegí los lotes y los insumos: acá vas a ver la superficie y lo que sale del depósito.</p>
      )}
      {(superficiePorGrupo.length > 0 || totalesInsumos.length > 0) && (
        <div>
          {superficiePorGrupo.length > 0 && (
            <div className="mb-3">
              <p className="text-sm font-medium">Superficie afectada: {formatCantidad(superficieTotal)} ha</p>
              <ul className="ml-4 list-disc text-sm text-ink-secondary">
                {superficiePorGrupo.map((g) => (
                  <li key={g.clave}>
                    <CultivoChip cultivo={g.cultivo} /> {g.campania}: <span className="font-data">{formatCantidad(g.superficie)}</span> ha
                  </li>
                ))}
              </ul>
            </div>
          )}
          {totalesInsumos.length > 0 && (
            <div>
              <p className="text-sm font-medium">Insumos</p>
              <ul className="ml-4 list-disc text-sm text-ink-secondary">
                {totalesInsumos.map((t, i) => (
                  <li key={i}>
                    {t.producto}: {formatCantidad(t.total)} {t.unidad}
                    {t.porGrupo.length > 1 && (
                      <ul className="ml-4 list-[circle]">
                        {t.porGrupo.map((g) => (
                          <li key={g.etiqueta}>
                            {g.etiqueta}: {formatCantidad(g.total)} {t.unidad}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <label className="mt-3 block text-sm">
        Observaciones
        <textarea rows={2} className={campoClass} value={observaciones} onChange={(e) => setObservaciones(e.target.value)} />
      </label>

      {error && <p className="text-status-danger">{error}</p>}

      {advertencias && (
        <div className="rounded border border-status-warning bg-status-warning-bg p-3">
          <p className="font-medium text-status-warning">El consumo dejaría stock negativo:</p>
          <ul className="list-disc pl-5 text-sm">
            {advertencias.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
          <div className="mt-2 flex gap-2">
            <button type="button" onClick={() => guardar(true)} className="inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover disabled:cursor-not-allowed disabled:opacity-60 h-8 px-3 text-sm">
              Confirmar igual
            </button>
            <button type="button" onClick={() => setAdvertencias(null)} className="rounded border border-border px-3 py-1.5 text-sm">
              Cancelar
            </button>
          </div>
        </div>
      )}

      </FormSection>
    </aside>
    <div className="lg:col-span-2">
      <BarraGuardar
        onGuardar={() => guardar(false)}
        onCancelar={() => router.back()}
        guardando={guardando}
        textoGuardar={orden ? "Guardar cambios" : "Planificar orden"}
      />
    </div>
    </div>
  );
}
