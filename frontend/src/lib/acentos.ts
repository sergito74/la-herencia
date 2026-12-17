/** Acento de color por tipo de cuenta (Cajas y socios): cajas = finance, socios = agro, condominio = livestock. */
export type Acento = "caja" | "socio" | "condominio";

export const ACENTO: Record<Acento, { borde: string; fondo: string; texto: string; cabeceraTabla: string; zebra: string }> = {
  caja: { borde: "border-l-finance", fondo: "bg-finance-light", texto: "text-finance", cabeceraTabla: "bg-finance-light text-finance", zebra: "even:bg-finance-light/30" },
  socio: { borde: "border-l-agro", fondo: "bg-agro-light", texto: "text-agro", cabeceraTabla: "bg-agro-light text-agro", zebra: "even:bg-agro-light/30" },
  condominio: { borde: "border-l-livestock", fondo: "bg-livestock-light", texto: "text-livestock", cabeceraTabla: "bg-livestock-light text-livestock", zebra: "even:bg-livestock-light/30" },
};
