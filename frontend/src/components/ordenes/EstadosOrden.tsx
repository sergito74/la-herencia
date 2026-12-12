"use client";

import { StatusBadge, type BadgeTone } from "@/components/ui/StatusBadge";
import type { EstadoOrden } from "@/services/ordenesApi";

const TONO: Record<EstadoOrden, BadgeTone> = {
  Planificada: "warning",
  Ejecutada: "success",
  Anulada: "danger",
};

export function BadgeEstadoOrden({ estado, parcial = false }: { estado: EstadoOrden; parcial?: boolean }) {
  if (parcial && estado === "Planificada") return <StatusBadge label="Ejecución parcial" tone="neutral" />;
  return <StatusBadge label={estado} tone={TONO[estado]} />;
}
