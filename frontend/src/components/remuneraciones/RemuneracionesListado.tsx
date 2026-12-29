"use client";

import Link from "next/link";
import { AdicionalSierra } from "@/components/remuneraciones/AdicionalSierra";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { fetchRemuneraciones, subirRecibo, urlRecibo, type Remuneracion } from "@/services/remuneracionesApi";
import { ApiError } from "@/services/apiClient";
import { urlDocumentoLocal } from "@/services/comprasApi";
import { SoloLectura } from "@/components/auth/SoloLectura";
import { ContactoLink } from "@/components/ui/ContactoLink";
import { ContactoSelect } from "@/components/ui/ContactoSelect";
import { DataTable, type DataTableColumn } from "@/components/ui/DataTable";
import { FilterBar, FilterSubmitButton } from "@/components/ui/FilterBar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { formatMoneda, formatFecha } from "@/lib/format";
import { LiquidacionForm } from "@/components/remuneraciones/NuevaLiquidacionForm";
import { PagoLiquidaciones, faltaLiquidacion } from "@/components/remuneraciones/PagoLiquidaciones";
import { Button } from "@/components/ui/Button";
import {
  BASE_DOCUMENTOS_RECIBOS,
  esReciboAusente,
  normalizarDocumentoOriginal,
} from "@/lib/documentoLocal";

function urlDelRecibo(r: Remuneracion): string {
  if (!esReciboAusente(r.recibo)) {
    return urlDocumentoLocal(normalizarDocumentoOriginal(r.recibo as string, BASE_DOCUMENTOS_RECIBOS));
  }
  return urlRecibo(r.idSalario);
}

function AdjuntarReciboAccion({ idSalario, onSubido }: { idSalario: number; onSubido: () => Promise<void> | void }) {
  const { showToast } = useToast();
  const [subiendo, setSubiendo] = useState(false);

  async function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0];
    e.target.value = "";
    if (!archivo) return;
    setSubiendo(true);
    try {
      await subirRecibo(idSalario, archivo);
      showToast("Recibo subido.", "success");
      await onSubido();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Error al subir el recibo.", "danger");
    } finally {
      setSubiendo(false);
    }
  }

  return (
    <label className="cursor-pointer text-finance underline">
      {subiendo ? "Subiendo…" : "Adjuntar/reemplazar"}
      <input type="file" accept="application/pdf" className="hidden" disabled={subiendo} onChange={handleChange} />
    </label>
  );
}

const MEDIO_PAGO: Record<string, string> = { socio: "socio", galicia: "Galicia", bna: "Banco Nación", caja: "caja" };

function buildColumns(
  onReciboSubido: () => Promise<void> | void,
  onEditar: (idSalario: number) => void,
  elegidos: Remuneracion[],
  alternar: (r: Remuneracion, si: boolean) => void
): DataTableColumn<Remuneracion>[] {
  return [
    {
      key: "elegir",
      header: "Pagar",
      render: (r) =>
        faltaLiquidacion(r) > 0 ? (
          <SoloLectura>
            <input type="checkbox" aria-label={`Elegir ${r.periodoLiquidado ?? "la liquidación"} para pagar`}
              disabled={elegidos.length > 0 && elegidos[0].idContacto !== r.idContacto}
              checked={elegidos.some((e) => e.idSalario === r.idSalario)}
              onChange={(e) => alternar(r, e.target.checked)} />
          </SoloLectura>
        ) : null,
    },
    {
      key: "acciones",
      header: "Acción",
      render: (r) => (
        <button
          type="button"
          onClick={() => onEditar(r.idSalario)}
          className="rounded border border-border bg-surface px-2.5 py-1 text-xs font-medium text-finance hover:bg-surface-sunken"
        >
          Ver / Editar
        </button>
      ),
    },
    {
      key: "adicional",
      header: "Adicional fuera de recibo",
      render: (r) =>
        r.idContacto === 374 && !r.periodoLiquidado?.toLowerCase().startsWith("adicional fuera de recibo") ? (
          <AdicionalSierra idSalario={r.idSalario} fechaSugerida={r.fechaPago ?? undefined} />
        ) : (
          "—"
        ),
    },
    {
      key: "trabajos",
      header: "Trabajos",
      render: (r) => (
        <Link
          className="text-finance underline"
          href={`/personal/trabajos-eventuales?idContacto=${r.idContacto ?? ""}&empleado=${encodeURIComponent(r.empleado ?? "")}&idSalario=${r.idSalario}`}
        >
          Ver / vincular
        </Link>
      ),
    },
    {
      key: "fechaPago",
      header: "Fecha de pago",
      numeric: true,
      sortValue: (r) => r.fechaPago,
      render: (r) => formatFecha(r.fechaPago),
    },
    { key: "periodoLiquidado", header: "Período", render: (r) => r.periodoLiquidado ?? "—" },
    {
      key: "empleado",
      header: "Empleado",
      sortValue: (r) => r.empleado,
      render: (r) =>
        r.idContacto != null ? (
          <ContactoLink idContacto={r.idContacto} razonSocial={r.empleado} tipoContacto="Empleado" />
        ) : (
          <span className="italic text-ink-muted">Contacto no disponible</span>
        ),
    },
    {
      key: "importe",
      header: "Importe liquidado (calculado)",
      align: "right",
      numeric: true,
      sortValue: (r) => r.importe,
      render: (r) => (r.importe != null ? formatMoneda(r.importe) : "—"),
    },
    {
      key: "pago",
      header: "Pago vinculado",
      render: (r) =>
        r.pagos?.length ? (
          <span title={r.pagos.map((p) => `${formatFecha(p.fecha)} ${p.medio === "socio" ? `pagó ${p.socio ?? "un socio"}` : MEDIO_PAGO[p.medio]} ${formatMoneda(p.importe)}`).join(" · ")}>
            {formatMoneda(r.pagado ?? 0)} · {[...new Set(r.pagos.map((p) => (p.medio === "socio" ? p.socio ?? "socio" : MEDIO_PAGO[p.medio])))].join(", ")}
          </span>
        ) : (
          <span className="text-ink-muted">—</span>
        ),
    },
    {
      key: "recibo",
      header: "Recibo",
      render: (r) => (
        <div className="flex items-center gap-3">
          <a
            href={urlDelRecibo(r)}
            target="_blank"
            rel="noopener noreferrer"
            title="Abrir recibo en una ventana nueva"
            className="text-finance underline"
          >
            Ver
          </a>
          <SoloLectura>
            <AdjuntarReciboAccion idSalario={r.idSalario} onSubido={onReciboSubido} />
          </SoloLectura>
        </div>
      ),
    },
  ];
}

export function RemuneracionesListado({
  highlightKey,
  empleadoInicial,
}: {
  highlightKey?: number;
  empleadoInicial?: string | null;
}) {
  const [empleado, setEmpleado] = useState<{ id: number | null; nombre: string | null }>({
    id: null,
    nombre: empleadoInicial ?? null,
  });
  const [appliedEmpleado, setAppliedEmpleado] = useState(empleadoInicial ?? "");
  const [page, setPage] = useState(1);
  const [mostrarAlta, setMostrarAlta] = useState(false);
  const [editandoId, setEditandoId] = useState<number | null>(null);
  const [elegidos, setElegidos] = useState<Remuneracion[]>([]);
  const [pagando, setPagando] = useState(false);
  const pageSize = 50;

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["remuneraciones", appliedEmpleado, page],
    queryFn: () => fetchRemuneraciones({ empleado: appliedEmpleado, page, pageSize }),
    enabled: appliedEmpleado !== "",
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setAppliedEmpleado(empleado.nombre ?? "");
  }

  return (
    <div className="space-y-3">
      <FilterBar onSubmit={handleSubmit}>
        <ContactoSelect
          label="Empleado"
          tipoContacto="Empleado"
          value={empleado.id}
          razonSocial={empleado.nombre}
          onChange={(id, nombre) => setEmpleado({ id, nombre })}
          placeholder="Buscar empleado…"
        />
        <FilterSubmitButton />
      </FilterBar>

      {!mostrarAlta && (
        <div className="flex items-center gap-3">
          <SoloLectura>
            <Button
              variant="primary"
              onClick={() => {
                setEditandoId(null);
                setMostrarAlta(true);
              }}
            >
              + Nueva liquidación
            </Button>
          </SoloLectura>
        </div>
      )}

      {mostrarAlta && (
        <LiquidacionForm
          onGuardada={async () => {
            setMostrarAlta(false);
            if (appliedEmpleado !== "") await refetch();
          }}
          onCancelar={() => setMostrarAlta(false)}
          onEditar={(id) => {
            setMostrarAlta(false);
            setEditandoId(id);
          }}
        />
      )}

      {editandoId && (
        <LiquidacionForm
          idSalario={editandoId}
          onGuardada={async () => {
            setEditandoId(null);
            await refetch();
          }}
          onCancelar={() => setEditandoId(null)}
        />
      )}

      {appliedEmpleado === "" && (
        <EmptyState icono="buscar" message="Elegí un empleado para ver sus liquidaciones" detalle="Vas a ver sus recibos, lo que se pagó de cada uno y podés registrar un pago (desde Giamigli o desde la cuenta de un socio)." />
      )}
      {appliedEmpleado !== "" && isLoading && <LoadingState />}
      {appliedEmpleado !== "" && isError && (
        <ErrorState message="Ocurrió un error al buscar liquidaciones." onRetry={() => refetch()} />
      )}

      {elegidos.length > 0 && !pagando && (
        <SoloLectura>
          <div className="flex flex-wrap items-center gap-3 rounded border border-border bg-surface-sunken p-3 text-sm">
            <span>
              {elegidos.length} {elegidos.length === 1 ? "liquidación elegida" : "liquidaciones elegidas"} de {elegidos[0].empleado} · falta pagar{" "}
              {formatMoneda(elegidos.reduce((s, e) => s + faltaLiquidacion(e), 0))}
            </span>
            <button type="button" className="inline-flex h-8 items-center rounded-md px-3 text-sm border border-border hover:bg-surface" onClick={() => setPagando(true)}>Pagar con un solo pago</button>
            <button type="button" className="text-finance underline" onClick={() => setElegidos([])}>Quitar selección</button>
          </div>
        </SoloLectura>
      )}
      {pagando && elegidos.length > 0 && (
        <SoloLectura>
          <PagoLiquidaciones
            key={elegidos.map((e) => e.idSalario).join("-")}
            liquidaciones={[...elegidos].sort((a, b) => (a.fechaPago ?? "").localeCompare(b.fechaPago ?? ""))}
            cancelar={() => setPagando(false)}
            onListo={async () => {
              setPagando(false);
              setElegidos([]);
              await refetch();
            }}
          />
        </SoloLectura>
      )}

      {appliedEmpleado !== "" && data && (
        <DataTable
          columns={buildColumns(
            async () => {
              await refetch();
            },
            (id) => {
              setMostrarAlta(false);
              setEditandoId(id);
              window.scrollTo({ top: 0, behavior: "smooth" });
            },
            elegidos,
            (r, si) => {
              setPagando(false);
              setElegidos((l) => (si ? [...l, r] : l.filter((x) => x.idSalario !== r.idSalario)));
            }
          )}
          rows={data.items}
          keyField={(r) => r.idSalario}
          emptyMessage="Sin resultados para esta búsqueda."
          page={data.page}
          pageSize={data.pageSize}
          total={data.total}
          onPageChange={setPage}
          highlightKey={highlightKey}
        />
      )}
    </div>
  );
}
