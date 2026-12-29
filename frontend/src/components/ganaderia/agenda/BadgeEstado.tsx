import type { EstadoTarea } from "@/services/ganaderiaApi";

const ETIQUETAS: Record<EstadoTarea, string> = {
  prevista: "Prevista",
  validada: "Validada",
  aprobada: "Aprobada",
  hecha: "Hecha",
  reprogramada: "Reprogramada",
  pendiente: "Pendiente (revisión)",
};

const CLASES: Record<EstadoTarea, string> = {
  prevista: "border-border bg-surface-sunken text-ink-secondary",
  validada: "border-finance bg-surface text-finance",
  aprobada: "border-finance bg-accion text-white",
  hecha: "border-status-success bg-status-success-bg text-status-success",
  reprogramada: "border-status-warning bg-status-warning-bg text-status-warning",
  pendiente: "border-status-danger bg-surface text-status-danger",
};

/** 053: etiqueta de estado de una tarea de agenda, en lenguaje de negocio (sin valores internos). */
export function BadgeEstado({ estado, atrasada }: { estado: EstadoTarea; atrasada?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1">
      <span className={`inline-block rounded-full border px-2 py-0.5 text-xs font-medium ${CLASES[estado]}`}>
        {ETIQUETAS[estado]}
      </span>
      {atrasada && estado !== "hecha" && (
        <span className="inline-block rounded-full border border-status-danger bg-status-danger px-2 py-0.5 text-xs font-medium text-white">
          Atrasada
        </span>
      )}
    </span>
  );
}
