"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RangoFechas } from "@/components/ui/RangoFechas";
import { Saldo } from "@/components/ui/Saldo";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import {
  fetchContactos,
  fetchMovimientos,
  fetchSaldo,
  urlExportarCuenta,
  type Contacto,
  type MovimientoCuentaCorriente,
} from "@/services/cuentasCorrientesApi";
import { OrigenMovimiento } from "@/components/cuentas-corrientes/OrigenMovimiento";
import { ArcaSubcuentas } from "@/components/cuentas-corrientes/ArcaSubcuentas";
import { ReasignarMovimientoButton } from "@/components/cuentas-corrientes/ReasignarMovimientoButton";
import { DataTable, type DataTableColumn, type SortState } from "@/components/ui/DataTable";
import { FilterBar, FilterField, FilterSubmitButton, filterInputClass } from "@/components/ui/FilterBar";
import { EncabezadoCuenta } from "@/components/cajas-efectivo/EncabezadoCuenta";
import Link from "next/link";
import { AvisoCuentaContacto, SOCIO_DE_CONTACTO } from "@/components/ui/AvisoCuentaContacto";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { ButtonLink } from "@/components/ui/Button";
import { formatMoneda, formatFecha, formatMonto } from "@/lib/format";

// Valores confirmados de `Tipo Contacto` contra datos reales (data-model.md).
const TIPOS_CONTACTO = [
  "Banco",
  "Comprador",
  "Consignatario",
  "Empleado",
  "Multiple",
  "Organismo",
  "Proveedor",
  "Tarjeta de Credito",
];

function buildColumns(onReasignado: () => void): DataTableColumn<MovimientoCuentaCorriente>[] {
  return [
  { key: "fecha", header: "Fecha", numeric: true, width: "w-[6rem]", sortValue: (m) => m.fecha, render: (m) => formatFecha(m.fecha) },
  { key: "documento", header: "Documento", width: "w-[14%]", sortValue: (m) => m.documento ?? "", render: (m) => <span className="block truncate" title={m.documento ?? ""}>{m.documento ?? ""}</span> },
  {
    key: "numeroDocumento",
    header: "Nro. documento",
    width: "w-[9rem]",
    numeric: true,
    sortValue: (m) => m.numeroDocumento ?? "",
    render: (m) => <span className="block truncate" title={m.numeroDocumento ?? ""}>{m.numeroDocumento ?? ""}</span>,
  },
  {
    key: "deuda",
    header: "Debe",
    align: "right",
    numeric: true,
    width: "w-[8.5rem]",
    sortValue: (m) => m.deuda,
    render: (m) => (m.deuda ? <span className="text-ink-primary">{formatMoneda(m.deuda)}</span> : ""),
  },
  {
    key: "credito",
    header: "Haber",
    align: "right",
    numeric: true,
    width: "w-[8.5rem]",
    sortValue: (m) => m.credito,
    render: (m) => (m.credito ? <span className="text-finance">{formatMoneda(m.credito)}</span> : ""),
  },
  {
    key: "saldoParcial",
    header: "Saldo",
    align: "right",
    numeric: true,
    width: "w-[13rem]",
    sortValue: (m) => m.saldoParcial,
    render: (m) => (
      <Saldo className="font-semibold" valor={m.saldoParcial} negativo="Debemos" positivo="A favor nuestro" />
    ),
  },
  {
    key: "dolares",
    header: "US$",
    align: "right",
    numeric: true,
    width: "w-[11rem]",
    render: (m) =>
      m.moneda === "Dolares" && m.importeOriginal != null ? (
        <span className="text-xs text-ink-secondary" title={m.tipoCambio ? `TC ${formatMonto(m.tipoCambio)}` : undefined}>
          {formatMoneda(Math.abs(m.importeOriginal), "Dolares")}
          {m.tipoCambio ? ` · TC ${formatMonto(m.tipoCambio)}` : ""}
        </span>
      ) : (
        ""
      ),
  },
  {
    key: "saldoDolares",
    header: "Saldo US$",
    align: "right",
    numeric: true,
    width: "w-[12rem]",
    render: (m) =>
      m.saldoDolares != null ? (
        <Saldo valor={m.saldoDolares} moneda="Dolares" negativo="Debemos" positivo="A favor nuestro" />
      ) : (
        ""
      ),
  },
  { key: "origen", header: "Origen", render: (m) => <span className="block truncate"><OrigenMovimiento origen={m.origen} /></span> },
  {
    key: "reasignar",
    header: "",
    width: "w-[6rem]",
    render: (m) => (
      <ReasignarMovimientoButton origenTipo={m.origenTipo} idOrigen={m.idOrigen} onReasignado={onReasignado} />
    ),
  },
  ];
}

/**
 * Búsqueda de contacto + saldo + movimientos (US1: FR-001, FR-002, FR-003,
 * FR-004, FR-005, FR-012, FR-013; US3: filtro por tipo, FR-002). Read-only:
 * no hay affordance de crear/editar/eliminar (FR-010). Migrado al design
 * system "Tierra & Cultivo" (design/agroux-frontend-redesign.md §5.3).
 */
/** 17/12/2026: pestañas del módulo con el mismo estilo que Cajas y Tesorería. */
export function PestanasCuentas({ activa }: { activa: "cuenta" | "saldos" | "historico" }) {
  const items = [
    { id: "cuenta", href: "/finanzas/cuentas-corrientes", label: "Cuenta de un contacto" },
    { id: "saldos", href: "/finanzas/cuentas-corrientes/saldos", label: "Saldos de todos los proveedores" },
    { id: "historico", href: "/finanzas/conciliacion-historico", label: "Conciliación histórica" },
  ];
  return <>{items.map((x) => (
    <Link key={x.id} href={x.href} aria-current={activa === x.id ? "page" : undefined}
      className={`-mb-px whitespace-nowrap border-b-2 px-2.5 py-1.5 ${activa === x.id ? "border-current font-semibold text-finance" : "border-transparent text-ink-secondary hover:text-ink-primary"}`}>
      {x.label}
    </Link>
  ))}</>;
}

export function CuentaCorriente() {
  const pestanas = <PestanasCuentas activa="cuenta" />;
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [tipoContacto, setTipoContacto] = useState("");
  const [appliedQ, setAppliedQ] = useState("");
  const [selected, setSelected] = useState<Contacto | null>(null);

  // Sugiere a medida que se escribe (como ContactoSelect en el resto del
  // sistema), sin esperar a un submit — pedido explícito del usuario
  // (2026-09-28): el filtro de contacto debía funcionar como autocomplete.
  useEffect(() => {
    const timer = setTimeout(() => setAppliedQ(q), 250);
    return () => clearTimeout(timer);
  }, [q]);

  // Vínculo transversal (design/erp-module-architecture.md §3.5): un link
  // "ver cuenta corriente" desde cualquier módulo (Compras, Arrendamientos,
  // Ventas de Hacienda, Impuestos, Remuneraciones) llega acá con
  // ?idContacto=&razonSocial=&tipoContacto= y selecciona el contacto de
  // una, sin pasar por el buscador.
  useEffect(() => {
    const idContacto = searchParams.get("idContacto");
    if (!idContacto) return;
    setSelected({
      idContacto: Number(idContacto),
      razonSocial: searchParams.get("razonSocial"),
      tipoContacto: searchParams.get("tipoContacto"),
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [fechaDesde, setFechaDesde] = useState("");
  const [fechaHasta, setFechaHasta] = useState("");
  const [appliedDates, setAppliedDates] = useState({ fechaDesde: "", fechaHasta: "" });
  const [page, setPage] = useState(1);
  const pageSize = 50;
  // Ordenamiento server-side (pedido explícito del usuario, 2026-09-28):
  // antes DataTable ordenaba solo las filas de la página cargada — con
  // `sort`+`onSortChange` controlados, el pedido de orden viaja al backend
  // y cubre TODOS los movimientos del contacto, no solo los 50 visibles.
  // 17/12/2026: por defecto, de los más recientes a los más viejos.
  const [sort, setSort] = useState<SortState>({ key: "fecha", direction: "desc" });

  const {
    data: contactosData,
    isLoading: loadingContactos,
    isError: errorContactos,
  } = useQuery({
    queryKey: ["cc-contactos", appliedQ, tipoContacto],
    queryFn: () =>
      fetchContactos({
        q: appliedQ || undefined,
        tipoContacto: tipoContacto || undefined,
      }),
    enabled: appliedQ.length >= 2 || tipoContacto.length > 0,
  });

  const { data: saldo, isLoading: loadingSaldo } = useQuery({
    queryKey: ["cc-saldo", selected?.idContacto],
    queryFn: () => fetchSaldo(selected!.idContacto),
    enabled: selected !== null,
  });

  const {
    data: movimientos,
    isLoading: loadingMovimientos,
    isError: errorMovimientos,
    refetch: refetchMovimientos,
  } = useQuery({
    queryKey: ["cc-movimientos", selected?.idContacto, appliedDates, page, pageSize, sort],
    queryFn: () =>
      fetchMovimientos(selected!.idContacto, {
        fechaDesde: appliedDates.fechaDesde || undefined,
        fechaHasta: appliedDates.fechaHasta || undefined,
        page,
        pageSize,
        sortBy: sort?.key,
        sortDir: sort?.direction,
      }),
    enabled: selected !== null && selected.idContacto !== 119,
  });

  function handleReasignado() {
    // El movimiento reasignado puede pasar a la cuenta corriente de OTRO
    // contacto — invalidamos saldos/movimientos en general, no solo los
    // del contacto seleccionado (022-reasignacion-contacto, US1).
    queryClient.invalidateQueries({ queryKey: ["cc-saldo"] });
    queryClient.invalidateQueries({ queryKey: ["cc-movimientos"] });
    queryClient.invalidateQueries({ queryKey: ["cc-saldos"] });
    refetchMovimientos();
  }

  const columns = useMemo(() => buildColumns(handleReasignado), [queryClient, refetchMovimientos]);

  function handleSelectContacto(contacto: Contacto) {
    setSelected(contacto);
    setPage(1);
    setSort({ key: "fecha", direction: "desc" });
    setAppliedDates({ fechaDesde: "", fechaHasta: "" });
    setFechaDesde("");
    setFechaHasta("");
  }

  function handleDateFilterSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setAppliedDates({ fechaDesde, fechaHasta });
  }

  return (
    <div className="space-y-2">
      {!selected && <EncabezadoCuenta titulo="Cuentas corrientes" acento="caja" pestanas={pestanas}
        ayuda="Buscar un contacto y ver su saldo y movimientos (solo lectura)." />}
      {/* 19/11/2026 (anatomía de hoja): con un contacto elegido, la búsqueda se oculta y todo va en una fila. */}
      {!selected && <FilterBar onSubmit={(e) => e.preventDefault()}>
        <FilterField label="Contacto">
          <input
            className={filterInputClass}
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setSelected(null);
            }}
            placeholder="Escribí al menos 2 letras de la razón social…"
          />
        </FilterField>
        <FilterField label="Tipo de contacto">
          <select
            className={filterInputClass}
            value={tipoContacto}
            onChange={(e) => {
              setTipoContacto(e.target.value);
              setSelected(null);
            }}
          >
            <option value="">Todos</option>
            {TIPOS_CONTACTO.map((tipo) => (
              <option key={tipo} value={tipo}>
                {tipo}
              </option>
            ))}
          </select>
        </FilterField>
      </FilterBar>}

      {loadingContactos && <LoadingState rows={3} />}
      {errorContactos && <ErrorState message="Ocurrió un error al buscar contactos." />}

      {!selected && q.trim().length < 2 && (
        <EmptyState icono="buscar" message="Buscá un proveedor, cliente o contacto"
          detalle="Escribí parte del nombre para ver su saldo, sus movimientos y qué documentos cancela cada pago."
          accion={<ButtonLink href="/finanzas/cuentas-corrientes/saldos" variant="secondary">Ver saldos de todos los proveedores</ButtonLink>} />
      )}

      {contactosData && !selected && (
        <>
          {contactosData.items.length === 0 && (
            <EmptyState icono="buscar" message="No hay contactos con ese nombre" detalle="Probá con otra parte del nombre o cambiá el tipo de contacto." />
          )}
          {contactosData.items.length > 0 && (
            <ul className="divide-y divide-border rounded-md border border-border bg-surface">
              {contactosData.items.map((contacto) => (
                <li key={contacto.idContacto}>
                  <button
                    type="button"
                    className="w-full px-4 py-2 text-left text-sm hover:bg-surface-sunken"
                    onClick={() => handleSelectContacto(contacto)}
                  >
                    {contacto.razonSocial ?? "—"}{" "}
                    <span className="text-ink-secondary">({contacto.tipoContacto ?? "sin tipo"})</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}

      {selected && (
        <div className="space-y-2">
          <EncabezadoCuenta
            titulo={`Cuenta corriente — ${selected.razonSocial ?? ""}`}
            acento="caja"
            ayuda="Saldo y movimientos del contacto (solo lectura). El saldo dice si le debemos o si está a favor nuestro."
            pestanas={pestanas}
            saldos={[
              { etiqueta: selected.tipoContacto ?? "Contacto", valor: <span className="block max-w-[22rem] truncate" title={selected.razonSocial ?? ""}>{selected.razonSocial ?? "—"}</span> },
              {
                etiqueta: selected.idContacto === 119 ? "Saldo contable histórico" : SOCIO_DE_CONTACTO[selected.idContacto] ? "Saldo nominal" : "Saldo",
                valor: saldo?.saldoParcial != null ? <Saldo valor={saldo.saldoParcial} negativo="Debemos" positivo="A favor nuestro" /> : "—",
                principal: true, cargando: loadingSaldo,
                nota: SOCIO_DE_CONTACTO[selected.idContacto] ? "No es deuda del socio: el contacto solo marca sus movimientos de banco." : undefined,
              },
              ...(saldo?.saldoDolares != null ? [{ etiqueta: saldo.moneda === "Pesos" ? "Saldo US$" : "Saldo US$ (gobierna)", valor: <Saldo valor={saldo.saldoDolares} moneda="Dolares" negativo="Debemos" positivo="A favor nuestro" /> }] : []),
            ]}
            extras={<>
              <a href={urlExportarCuenta(selected.idContacto, { fechaDesde: appliedDates.fechaDesde || undefined, fechaHasta: appliedDates.fechaHasta || undefined })}
                className="flex h-8 items-center rounded-md border border-border bg-surface px-3 text-sm hover:bg-surface-sunken">
                {selected.idContacto === 119 ? "Exportar cuenta completa" : "Exportar a Excel"}
              </a>
              <button type="button" onClick={() => setSelected(null)}
                className="h-8 rounded-md bg-finance px-4 text-sm font-medium text-white shadow-sm hover:bg-finance/90">Cambiar contacto</button>
            </>}
            aviso={<AvisoCuentaContacto idContacto={selected.idContacto} />}
            filtros={<RangoFechas etiqueta="" valor={{ desde: fechaDesde, hasta: fechaHasta }}
              onChange={(r) => { setFechaDesde(r.desde); setFechaHasta(r.hasta); setPage(1); setAppliedDates({ fechaDesde: r.desde, fechaHasta: r.hasta }); }} />}
          />

          {selected.idContacto === 119 && <ArcaSubcuentas key={`${selected.idContacto}-${appliedDates.fechaDesde}-${appliedDates.fechaHasta}`} fechaDesde={appliedDates.fechaDesde} fechaHasta={appliedDates.fechaHasta} />}
          {selected.idContacto !== 119 && loadingMovimientos && <LoadingState />}
          {selected.idContacto !== 119 && errorMovimientos && <ErrorState message="Ocurrió un error al obtener movimientos." />}

          {selected.idContacto !== 119 && movimientos && (
            <DataTable
              columns={columns}
              rows={movimientos.items}
              keyField={(m) => `${m.fecha}-${m.numeroDocumento}-${m.documento}`}
              layout="fixed"
              stickyHeader
              acento="caja"
              emptyMessage="Sin movimientos para el período seleccionado."
              page={movimientos.page}
              pageSize={movimientos.pageSize}
              total={movimientos.total}
              onPageChange={setPage}
              sort={sort}
              onSortChange={(next) => {
                setSort(next);
                setPage(1);
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}
