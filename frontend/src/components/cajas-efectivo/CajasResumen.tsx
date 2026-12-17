"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { SoloLectura } from "@/components/auth/SoloLectura";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { formatCantidad, formatFecha, formatMoneda } from "@/lib/format";
import { fetchSaldoCaja, listarArqueosCaja, monedaCaja, type CajaSlug } from "@/services/cajasEfectivoApi";
import { fetchSocios } from "@/services/cuentasSociosApi";
import { ACENTO, type Acento } from "@/lib/acentos";
import { EncabezadoCuenta } from "./EncabezadoCuenta";

const CAJAS: { slug: CajaSlug; nombre: string; detalle: string }[] = [
  { slug: "giamigli-sa", nombre: "Caja Giamigli SA", detalle: "Efectivo de la empresa" },
  { slug: "giamigli-dolares", nombre: "Caja Giamigli US$", detalle: "Tenencia y movimientos de billetes en dólares" },
  { slug: "campo-chica", nombre: "Caja chica del campo", detalle: "Gastos menores en La Herencia" },
];

const AYUDA = "Saldo de cada caja de efectivo y de la cuenta de cada socio. Deuda actualizada = kg de novillo × INMAG de hoy + US$ × dólar BNA de hoy. Positivo: el socio le debe a la empresa; negativo: a favor del socio.";

/** Tarjeta clicable con el acento del tipo de cuenta (mismo lenguaje visual que el encabezado de cada cuenta). */
function Tarjeta({ href, acento, titulo, valor, nota, pie, accion }: {
  href: string; acento: Acento; titulo: string; valor: React.ReactNode; nota?: React.ReactNode; pie?: React.ReactNode; accion?: React.ReactNode;
}) {
  const a = ACENTO[acento];
  return (
    <article className={`group relative rounded-md border border-border border-l-4 ${a.borde} bg-surface shadow-sm transition-shadow hover:shadow-md`}>
      <Link href={href} className="absolute inset-0 z-0" aria-label={titulo} />
      <div className={`flex items-center justify-between rounded-tr-md ${a.fondo} px-3 py-1.5`}>
        <h3 className={`text-[11px] font-semibold uppercase tracking-wide ${a.texto}`}>{titulo}</h3>
        {accion && <div className="relative z-10">{accion}</div>}
      </div>
      <div className="px-3 py-2">
        <p className="font-data text-xl font-semibold text-ink-primary">{valor}</p>
        {nota && <p className="text-xs text-ink-secondary">{nota}</p>}
        {pie && <p className="font-data mt-1 text-xs text-ink-muted">{pie}</p>}
      </div>
    </article>
  );
}

function TarjetaCaja({ slug, nombre }: (typeof CAJAS)[number]) {
  const saldo = useQuery({ queryKey: ["caja-efectivo-saldo", slug], queryFn: () => fetchSaldoCaja(slug) });
  const arqueo = useQuery({ queryKey: ["caja-arqueos", slug, 1], queryFn: () => listarArqueosCaja(slug) });
  const ultimo = arqueo.data?.items[0];
  const dif = ultimo ? Number(ultimo.diferenciaVigenteDecimal) : 0;
  return (
    <Tarjeta href={`/finanzas/cajas-efectivo/${slug}`} acento="caja" titulo={nombre}
      valor={saldo.isLoading ? "…" : saldo.isError ? "—" : formatMoneda(saldo.data?.saldo ?? 0, monedaCaja(slug))}
      nota={ultimo ? (dif === 0 ? <span className="text-status-success">✓ Arqueo {formatFecha(ultimo.fechaCorte)}</span> : <span className="text-status-danger">Arqueo {formatFecha(ultimo.fechaCorte)} · dif. {formatMoneda(dif, monedaCaja(slug))}</span>) : "Sin arqueos"}
      accion={<SoloLectura><Link href={`/finanzas/cajas-efectivo/${slug}?nuevo=1`} className="text-xs font-medium text-finance hover:underline">+ Movimiento</Link></SoloLectura>} />
  );
}

export function CajasResumen() {
  const socios = useQuery({ queryKey: ["cuentas-socios"], queryFn: fetchSocios });
  return (
    <div>
      <EncabezadoCuenta titulo="Cajas y cuentas de socios" acento="caja" ayuda={AYUDA} />
      <div className="space-y-4">
        <section>
          <h2 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-ink-muted">Cajas de efectivo</h2>
          <div className="grid gap-3 md:grid-cols-3">
            {CAJAS.map((c) => <TarjetaCaja key={c.slug} {...c} />)}
          </div>
        </section>
        <section>
          <h2 className="mb-2 text-[11px] font-medium uppercase tracking-wide text-ink-muted">Socios y Condominio</h2>
          {socios.isLoading && <LoadingState />}
          {socios.isError && <ErrorState message="No se pudieron cargar las cuentas de socios." onRetry={() => socios.refetch()} />}
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {[...(socios.data?.socios ?? [])].sort((x, y) => Number(x.idSocio === 3) - Number(y.idSocio === 3)).map((s) => {
              const a = s.actualizada;
              const deuda = a?.deudaActualizada ?? s.saldo;
              const cond = s.idSocio === 3;
              return (
                <Tarjeta key={s.idSocio} href={`/finanzas/cuentas-socios/${s.idSocio}`} acento={cond ? "condominio" : "socio"}
                  titulo={cond ? "Condominio LSC" : s.nombre}
                  valor={formatMoneda(Math.abs(deuda))}
                  nota={deuda > 0 ? (cond ? "Le debe a Giamigli" : "Le debe a la empresa") : deuda < 0 ? (cond ? "A favor del Condominio" : "A favor del socio") : "Sin saldo"}
                  pie={a && <>{formatCantidad(a.kgCarne)} kg · {formatMoneda(a.dolares, "Dolares")}{a.mutuoUSD !== 0 && ` · mutuo ${formatMoneda(a.mutuoUSD, "Dolares")}`}</>}
                  accion={cond && <Link href="/finanzas/cajas-efectivo/condominio-lsc" className="text-xs font-medium text-livestock hover:underline">Vinculados</Link>} />
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
