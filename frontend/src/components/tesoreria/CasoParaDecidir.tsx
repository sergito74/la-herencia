'use client';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { SoloLectura } from '@/components/auth/SoloLectura';
import { useToast } from '@/components/ui/Toast';
import { confirmarPropuesta, reintentarPendiente, type CasoParaDecidir as Caso } from '@/services/integracionPagosApi';

/** 056: lo que quedó para decidir al conciliar este renglón (orden de pago o imputación que el sistema no resolvió solo). */
export function CasoParaDecidir({ caso, detalle = false }: { caso: Caso; detalle?: boolean }) {
  const qc = useQueryClient();
  const { showToast } = useToast();
  const accion = useMutation({
    mutationFn: async () => {
      if (caso.estado === 'Propuesta') { await confirmarPropuesta(caso.idPropagacion); return 'Imputación confirmada'; }
      const r = await reintentarPendiente(caso.idPropagacion);
      return r.estado === 'Pendiente' ? 'Todavía falta el dato para resolverlo' : 'Resuelto';
    },
    onSuccess: (m) => { showToast(m, 'success'); qc.invalidateQueries(); },
    onError: (e: Error) => showToast(e.message, 'danger'),
  });
  return (
    <div className="mt-1 space-y-1 text-xs text-status-warning">
      <div>{caso.motivo ?? 'Falta una decisión'}</div>
      {detalle && caso.efectos.length > 0 && (
        <ul className="list-disc pl-4 text-ink-secondary">{caso.efectos.map((e, i) => <li key={i}>{e.efectoTexto}</li>)}</ul>
      )}
      <SoloLectura>
        <button type="button" disabled={accion.isPending} onClick={(e) => { e.stopPropagation(); accion.mutate(); }}
          className="rounded border border-border px-2 py-0.5 text-ink-primary hover:bg-surface-sunken disabled:opacity-50">
          {caso.estado === 'Propuesta' ? 'Confirmar imputación' : 'Volver a evaluar'}
        </button>
      </SoloLectura>
    </div>
  );
}
