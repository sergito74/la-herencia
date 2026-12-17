"use client";

import { EncabezadoCuenta, Pestana } from "@/components/cajas-efectivo/EncabezadoCuenta";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { MEDIO_LABELS, MovimientosPorMedio } from "@/components/tesoreria/MovimientosPorMedio";
import { CargaExtracto } from "@/components/tesoreria/CargaExtracto";
import { Inversiones } from "@/components/tesoreria/Inversiones";
import { ValoresPropios } from "@/components/tesoreria/ValoresPropios";
import { ListadosEstudio } from "@/components/tesoreria/ListadosEstudio";
import { NuevosParaRevisar } from "@/components/documentos-nuevos/NuevosParaRevisar";
import type { Medio } from "@/services/tesoreriaApi";

const MEDIOS: Medio[] = [
  "bna",
  "galicia",
  "mercado-libre",
  "efectivo",
  "valores-propios",
  "valores-recibidos",
  "tarjetas",
];

function isMedio(value: string | null): value is Medio {
  return MEDIOS.includes(value as Medio);
}

export default function TesoreriaPage() {
  const searchParams = useSearchParams();
  const medioParam = searchParams.get("medio");
  // 19/11/2026: "Inversiones" (plazos fijos y Fondo Fima) es una pestaña más, aunque no es un medio de movimientos.
  const [medio, setMedio] = useState<Medio | "inversiones">(medioParam === "inversiones" ? "inversiones" : isMedio(medioParam) ? medioParam : "bna");
  const highlight = searchParams.get("highlight");

  const ayuda = "Consulta y conciliación de movimientos por banco, caja, valores y tarjetas.";
  const GRUPOS: { grupo: string; items: (Medio | "inversiones")[] }[] = [
    { grupo: "Bancos", items: ["bna", "galicia", "mercado-libre"] },
    { grupo: "Valores", items: ["valores-propios", "valores-recibidos"] },
    { grupo: "Otros", items: ["efectivo", "tarjetas", "inversiones"] },
  ];
  const pestanas = <>{GRUPOS.map((g, i) => (
    <div key={g.grupo} className={`flex items-center gap-0.5 ${i ? "ml-3 border-l border-border pl-3" : ""}`}>
      <span className="mr-1 text-[11px] font-medium uppercase tracking-wide text-ink-muted">{g.grupo}</span>
      {g.items.map((m) => <Pestana key={m} activa={medio === m} onClick={() => setMedio(m)}>{m === "inversiones" ? "Inversiones" : MEDIO_LABELS[m]}</Pestana>)}
    </div>
  ))}</>;
  const extras = <><ListadosEstudio modo="chip" /><CargaExtracto /></>;

  return (
    <main className="mx-auto max-w-none px-6 py-2">
      <Suspense fallback={null}>
        <NuevosParaRevisar modulo="tesoreria" />
      </Suspense>
      {medio === "inversiones" || medio === "valores-propios" ? (
        <>
          <EncabezadoCuenta titulo="Tesorería" acento="caja" ayuda={ayuda} pestanas={pestanas} extras={extras} />
          {medio === "inversiones" ? <Inversiones /> : <ValoresPropios />}
        </>
      ) : (
        <MovimientosPorMedio key={medio} medio={medio} highlightKey={highlight ? Number(highlight) : undefined} pestanas={pestanas} extras={extras} ayuda={ayuda} />
      )}
    </main>
  );
}
