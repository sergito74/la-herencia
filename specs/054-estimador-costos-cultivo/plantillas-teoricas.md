# Plantillas teóricas de implantación por cultivo — La Herencia (Tapalqué)

Fecha: 10/12/2026. Autor: agente agrícola (`.github/agents/05-agricultural-production-specialist.agent.md`).

## Cómo se armaron

- **Práctica real:** órdenes de trabajo del sistema (WC, solo lectura) de las campañas 2022/23 a 2026/27, agrupadas por cultivo, mes de ejecución, labor y tipo de insumo (`Ordenes_Trabajo` + `Ordenes_Trabajo_Insumos` + `Ordenes_Trabajo_Distrib` + `vw_ProductosBase`).
- **Criterio técnico:** INTA y CREA (ver Fuentes). Donde el campo no muestra una pasada pero la técnica la justifica según monitoreo, la etapa queda **Condicional**.
- **Convenciones:** `S` = fecha de siembra (fecha de ejecución de la orden de Siembra del cultivo y campaña). `S-60` = 60 días antes. Los meses son los del centro bonaerense.
- **Cumplida** siempre significa: existe evidencia en el sistema dentro de la ventana, imputada al cultivo y campaña (por `Ordenes_Trabajo_Distrib`, factura o remito). Una orden **ejecutada** sin factura cuenta como cumplida (rubro B de la foto de costo); una orden pendiente no.
- La etapa de seguimiento La Esperanza va en todos los cultivos y se estima **completa** (12 cuotas sep–ago).

Momentos válidos: `presiembra`, `siembra`, `post_emergente`, `proteccion`, `refertilizacion`, `seguimiento`, `otra_post`.

### Qué muestran las órdenes (resumen)

| Cultivo | Pasadas observadas por campaña |
|---|---|
| Soja primera | 2–3 pulverizaciones de barbecho (jul, sep, oct; herbicida + coadyuvante, en oct con insecticida); siembra nov–dic con semilla + arrancador + curasemilla (fungicida); post-emergente dic–ene; fungicida + insecticida en mar (22/23 y 25/26). |
| Soja segunda | Siembra dic–ene con semilla, arrancador y curasemilla; pulverización de presiembra/post en dic–ene; protección en feb–mar (22/23, 24/25). |
| Maíz temprano | 2–3 barbechos (jul–oct, con insecticida en el último); siembra oct (nov en 23/24) con semilla + fertilizante; urea en nov–ene (Fertilización terrestre); post-emergente nov–ene. |
| Maíz diferido | Barbechos jul–nov; siembra dic (nov 23/24, ene 25/26); urea ene; post-emergente. |
| Girasol | Barbechos jun–oct; siembra oct–nov con semilla + fertilizante; urea en dic (25/26); post-emergente dic con insecticida. |
| Trigo | Barbecho/presiembra jun con insecticida; siembra jun–jul con semilla, fertilizante y curasemilla; urea ago; fungicida (± herbicida) sep y nov. 25/26 no sembrado (inundación). |
| Sorgo | Barbechos jul–oct; siembra oct–nov con semilla + fertilizante; urea nov–ene; post-emergente dic. |

---

## 1. Soja primera (SJ1)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| SJ1-01 | Barbecho largo (1.ª pasada) | presiembra | jun–ago (S-150 a S-90) | Pulverización terrestre | Glifosato, 2,4-D o dicamba, coadyuvante | Obligatoria | Orden de Pulverización ejecutada con herbicida, imputada a Soja 1.ª de la campaña, dentro de la ventana |
| SJ1-02 | Barbecho con residual | presiembra | sep–oct (S-75 a S-40) | Pulverización terrestre | Glifosato + residual (atrazina en barbecho temprano, S-metolacloro, sulfentrazone/flumioxazin), coadyuvante | Obligatoria | Orden de Pulverización ejecutada con herbicida residual (por ingrediente activo) en la ventana |
| SJ1-03 | Presiembra / quemado | presiembra | oct–nov (S-30 a S-1) | Pulverización terrestre | Glifosato, graminicida (cletodim), insecticida (oruga/bicho bolita) | Obligatoria | Orden de Pulverización ejecutada en S-30..S-1 con herbicida |
| SJ1-04 | Rolo triturador / disco | presiembra | ago–oct | Rolo / disco (Sabattini) | — | Condicional: casi segura si el cultivo antecesor fue **girasol** (cañas del rastrojo); en otro caso solo si hay rastrojo voluminoso o piso desparejo | Factura de Sabattini o orden de rolo/disco imputada a la campaña y cultivo |
| SJ1-05 | Siembra | siembra | 15/nov–10/dic (S) | Siembra (Agustín Santos) | Semilla (70–75 kg/ha), inoculante, curasemilla, arrancador 7-40 (~40 kg/ha) | Obligatoria | Orden de Siembra ejecutada con semilla imputada al cultivo **y** factura de siembra imputada (si falta factura, cuenta como B) |
| SJ1-06 | Post-emergente temprano | post_emergente | S+15 a S+45 (dic–ene) | Pulverización terrestre | Glifosato, graminicida, insecticida (defoliadoras/trips) | Obligatoria | Orden de Pulverización ejecutada en S+1..S+60 con herbicida |
| SJ1-07 | Fungicida + insecticida | proteccion | R3–R5 / feb–mar | Pulverización terrestre (o aérea) | Fungicida estrobilurina + triazol, insecticida (piretroide/chinches) | Condicional: EFC en R3, chinches ≥ 1/m (verde) o 0,5/m (alfalfa) en R5, defoliación | Orden ejecutada con fungicida y/o insecticida entre ene y mar |
| SJ1-08 | Insecticida complementario | otra_post | R5–R6 / mar | Pulverización terrestre | Insecticida (chinches) | Condicional: reinfestación sobre umbral después de SJ1-07 | Segunda orden con insecticida en mar, distinta de SJ1-07 |
| SJ1-09 | Seguimiento agrícola La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas del Fideicomiso La Esperanza del ciclo repartidas al cultivo; se estima completa aunque falten cuotas |

## 2. Soja segunda (SJ2)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| SJ2-01 | Presiembra sobre rastrojo de trigo | presiembra | dic–ene (S-10 a S-1) | Pulverización terrestre | Glifosato, 2,4-D/dicamba, residual corto, insecticida | Obligatoria | Orden de Pulverización ejecutada con herbicida, imputada a Soja 2.ª, en S-15..S |
| SJ2-02 | Siembra | siembra | 15/dic–15/ene (S) | Siembra | Semilla, inoculante, curasemilla. **Sin arrancador**: la fertilización se hace en el trigo antecesor (doble cultivo) | Obligatoria | Orden de Siembra ejecutada con semilla + factura de siembra imputada |
| SJ2-03 | Post-emergente | post_emergente | S+20 a S+50 (ene–feb) | Pulverización terrestre | Glifosato, graminicida, insecticida | Obligatoria | Orden de Pulverización ejecutada con herbicida en S+1..S+60 |
| SJ2-04 | Fungicida + insecticida | proteccion | R3–R5 / feb–mar | Pulverización terrestre | Fungicida, insecticida (chinches/defoliadoras) | Condicional: mismos umbrales que SJ1-07 | Orden ejecutada con fungicida o insecticida en feb–mar |
| SJ2-05 | Seguimiento La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas La Esperanza del ciclo. En lote doble cultivo la cuota de esas ha se divide **50% Trigo / 50% Soja segunda** |

## 3. Maíz temprano (MZ)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| MZ-01 | Barbecho largo | presiembra | jun–ago (S-100 a S-60) | Pulverización terrestre | Glifosato, 2,4-D/dicamba, coadyuvante | Obligatoria | Orden de Pulverización ejecutada con herbicida imputada a Maíz |
| MZ-02 | Barbecho con residual | presiembra | sep (S-45 a S-20) | Pulverización terrestre | Glifosato + atrazina / S-metolacloro | Obligatoria | Orden ejecutada con herbicida residual en la ventana |
| MZ-03 | Presiembra | presiembra | sep–oct (S-15 a S-1) | Pulverización terrestre | Glifosato, insecticida de suelo/cortadoras | Condicional: rebrote de malezas o plagas de suelo | Orden ejecutada en S-15..S-1 |
| MZ-04 | Siembra | siembra | 1/oct–31/oct (S) | Siembra | Semilla híbrida, fertilizante arrancador (MAP/7-40), curasemilla si no viene tratada | Obligatoria | Orden de Siembra ejecutada con semilla + factura de siembra imputada |
| MZ-05 | Refertilización nitrogenada | refertilizacion | V4–V6 / S+30 a S+60 (nov–dic) | Fertilización terrestre | Urea (o UAN) | Obligatoria | Orden de Fertilización terrestre ejecutada con fertilizante nitrogenado imputada a Maíz |
| MZ-06 | Post-emergente | post_emergente | S+20 a S+60 (nov–dic) | Pulverización terrestre | Herbicida post (atrazina/dicamba/topramezone), insecticida (cogollero) | Obligatoria | Orden ejecutada con herbicida en S+1..S+70 |
| MZ-07 | Control de cogollero / fungicida | proteccion | V8–R1 / dic–ene | Pulverización terrestre | Insecticida, fungicida (tizón) | Condicional: daño de cogollero > 20 % de plantas o tizón con clima favorable | Orden ejecutada con insecticida o fungicida en dic–ene, distinta de MZ-06 |
| MZ-08 | Seguimiento La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas La Esperanza del ciclo repartidas al cultivo |

## 4. Maíz diferido (MZD)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| MZD-01 | Barbecho largo | presiembra | jun–ago | Pulverización terrestre | Glifosato, 2,4-D/dicamba | Obligatoria | Orden de Pulverización ejecutada con herbicida imputada a Maíz diferido |
| MZD-02 | Barbecho con residual | presiembra | sep–nov (S-60 a S-20) | Pulverización terrestre | Glifosato + atrazina / residual, insecticida | Obligatoria | Orden ejecutada con herbicida residual en la ventana |
| MZD-03 | Presiembra | presiembra | nov–dic (S-15 a S-1) | Pulverización terrestre | Glifosato | Condicional: rebrote de malezas | Orden ejecutada en S-15..S-1 |
| MZD-04 | Siembra | siembra | 1/dic–15/ene (S); enero no es lo normal pero puede pasar según el año | Siembra | Semilla híbrida, fertilizante arrancador, curasemilla | Obligatoria | Orden de Siembra ejecutada con semilla + factura de siembra imputada |
| MZD-05 | Refertilización nitrogenada | refertilizacion | V4–V6 / ene | Fertilización terrestre | Urea | Obligatoria | Orden de Fertilización terrestre ejecutada con N imputada a Maíz diferido |
| MZD-06 | Post-emergente | post_emergente | S+20 a S+50 (ene) | Pulverización terrestre | Herbicida post, insecticida (cogollero, más presión en siembras tardías) | Obligatoria | Orden ejecutada con herbicida en S+1..S+60 |
| MZD-07 | Control de cogollero / fungicida | proteccion | ene–feb | Pulverización terrestre | Insecticida, fungicida | Condicional: cogollero sobre umbral o tizón/roya | Orden ejecutada con insecticida o fungicida, distinta de MZD-06 |
| MZD-08 | Seguimiento La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas La Esperanza del ciclo repartidas al cultivo |

## 5. Girasol (GI)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| GI-01 | Barbecho largo | presiembra | jun–ago (S-120 a S-60) | Pulverización terrestre | Glifosato, 2,4-D (lejos de la siembra), insecticida | Obligatoria | Orden de Pulverización ejecutada con herbicida imputada a Girasol |
| GI-02 | Barbecho con residual | presiembra | sep (S-45 a S-20) | Pulverización terrestre | Glifosato + residual compatible (S-metolacloro, flurocloridona), coadyuvante | Obligatoria | Orden ejecutada con herbicida residual en la ventana |
| GI-03 | Presiembra + plagas de suelo | presiembra | oct (S-15 a S-1) | Pulverización terrestre | Glifosato, insecticida (cortadoras), cebo para babosas | Condicional: monitoreo de babosas/cortadoras sobre rastrojo de maíz | Orden ejecutada en S-15..S-1 con herbicida o insecticida |
| GI-04 | Siembra | siembra | 20/sep–15/nov (S), suelo > 8–10 °C | Siembra | Semilla híbrida (45–55 mil pl/ha), fertilizante arrancador, curasemilla | Obligatoria | Orden de Siembra ejecutada con semilla + factura de siembra imputada |
| GI-05 | Post-emergente | post_emergente | S+20 a S+45 (nov–dic) | Pulverización terrestre | Graminicida, herbicida post (según híbrido CL/IMI), insecticida | Obligatoria | Orden ejecutada con herbicida en S+1..S+60 |
| GI-06 | Refertilización nitrogenada | refertilizacion | V6–V8 / dic | Fertilización terrestre | Urea | Condicional: variable según el año y el diagnóstico de N (no se hace siempre) | Orden de Fertilización terrestre ejecutada con N imputada a Girasol |
| GI-07 | Fungicida / insecticida | proteccion | R1–R5 / ene | Pulverización terrestre | Fungicida (Phoma, Alternaria, Sclerotinia), insecticida (isoca medidora, chinche) | Condicional: enfermedad foliar en hojas medias o defoliación sobre umbral | Orden ejecutada con fungicida o insecticida en ene–feb |
| GI-08 | Seguimiento La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas La Esperanza del ciclo repartidas al cultivo |

## 6. Trigo (TR)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| TR-01 | Barbecho de verano/otoño | presiembra | feb–abr (S-120 a S-60) | Pulverización terrestre | Glifosato, 2,4-D/dicamba, residual (metsulfurón) | Condicional: enmalezamiento del rastrojo de verano | Orden de Pulverización ejecutada con herbicida imputada a Trigo en la ventana |
| TR-02 | Presiembra | presiembra | may–jun (S-20 a S-1) | Pulverización terrestre | Glifosato, 2,4-D, insecticida | Obligatoria | Orden ejecutada en S-30..S-1 con herbicida |
| TR-03 | Siembra | siembra | 15/may–20/jul (S) | Siembra | Semilla, curasemilla (fungicida), fertilizante fosforado (MAP/PDA), N de base | Obligatoria | Orden de Siembra ejecutada con semilla + factura de siembra imputada |
| TR-04 | Refertilización al macollaje | refertilizacion | Z2.2–Z3.0 / ago | Fertilización terrestre | Urea (o UAN + azufre) | Obligatoria | Orden de Fertilización terrestre ejecutada con N imputada a Trigo |
| TR-05 | Herbicida post-emergente | post_emergente | Z2.2–Z3.1 / ago–sep | Pulverización terrestre | Metsulfurón, dicamba, 2,4-D, graminicida (pinoxaden) | Obligatoria | Orden ejecutada con herbicida en S+30..S+110 |
| TR-06 | Fungicida (1.ª aplicación) | proteccion | Z3.1–Z3.9 / sep–oct | Pulverización terrestre | Fungicida triazol + estrobilurina (± carboxamida) | Condicional: roya amarilla/hoja o mancha amarilla sobre umbral, según susceptibilidad de la variedad | Orden ejecutada con fungicida en sep–oct |
| TR-07 | Fungicida de espiga / insecticida | otra_post | Z6.0 (floración) / nov | Pulverización terrestre | Fungicida (fusariosis), insecticida (pulgón, oruga) | Condicional: pronóstico de fusariosis o plaga sobre umbral | Orden ejecutada con fungicida o insecticida en nov, distinta de TR-06 |
| TR-08 | Seguimiento La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas La Esperanza del ciclo repartidas al cultivo |

## 7. Sorgo (SG)

| Código | Etapa | Momento | Ventana típica | Labor | Insumos típicos | Oblig./Cond. | Criterio de "cumplida" |
|---|---|---|---|---|---|---|---|
| SG-01 | Barbecho largo | presiembra | jul–ago (S-120 a S-80) | Pulverización terrestre | Glifosato, 2,4-D/dicamba | Obligatoria | Orden de Pulverización ejecutada con herbicida imputada a Sorgo |
| SG-02 | Barbecho con residual | presiembra | sep (S-60 a S-30) | Pulverización terrestre | Glifosato + atrazina | Obligatoria | Orden ejecutada con herbicida residual en la ventana |
| SG-03 | Presiembra | presiembra | oct (S-20 a S-1) | Pulverización terrestre | Glifosato, insecticida | Condicional: rebrote de malezas o plagas de suelo | Orden ejecutada en S-20..S-1 |
| SG-04 | Siembra | siembra | 20/oct–10/dic (S) | Siembra | Semilla híbrida (con protector/antídoto para S-metolacloro), curasemilla, fertilizante arrancador | Obligatoria | Orden de Siembra ejecutada con semilla + factura de siembra imputada |
| SG-05 | Refertilización nitrogenada | refertilizacion | V4–V6 / nov–ene | Fertilización terrestre | Urea | Obligatoria | Orden de Fertilización terrestre ejecutada con N imputada a Sorgo |
| SG-06 | Post-emergente | post_emergente | S+20 a S+50 (dic) | Pulverización terrestre | Atrazina, 2,4-D/dicamba (o imazapir en híbridos IMI), insecticida | Obligatoria | Orden ejecutada con herbicida en S+1..S+60 |
| SG-07 | Pulgón amarillo / insecticida | proteccion | ene–mar | Pulverización terrestre | Insecticida (sulfoxaflor, flupyradifurone) | Condicional: recuento confiable de pulgón amarillo sobre umbral | Orden ejecutada con insecticida en ene–mar, distinta de SG-06 |
| SG-08 | Seguimiento La Esperanza | seguimiento | sep–ago (12 cuotas) | Asesoramiento | — | Obligatoria | Facturas La Esperanza del ciclo repartidas al cultivo |

---

## Reglas comunes para el estimador

1. La ventana se ancla a la fecha real de siembra si ya existe; si no, a la fecha típica del cultivo.
2. Una orden con varios cultivos en `Ordenes_Trabajo_Distrib` cumple la etapa de **cada** cultivo al que se distribuye.
3. Una orden puede cumplir una sola etapa por cultivo: se asigna a la etapa de ventana más cercana; las órdenes que sobran quedan como "pasada adicional" (costo real, no etapa nueva).
4. "Fungicida" en una orden de Siembra es curasemilla: pertenece a la etapa de siembra, no a protección.
5. Condicional no cumplida y fuera de ventana = no ocurrió (costo 0). Condicional dentro de ventana = se estima con la probabilidad histórica del cultivo (cuántas campañas la tuvieron).

## Respuestas de Sergio (10/12/2026) — plantillas aprobadas, versión 2026.1

1. **Protección en soja primera (SJ1-07):** es condicional. Depende de que aparezcan insectos u hongos ese año; si no aparecen, no se aplica.
2. **Rolo o disco (SJ1-04):** depende del cultivo antecesor. Si fue girasol, casi seguro se pasa el rolo triturador por las cañas del rastrojo. Esto vale para cualquier cultivo que siga a un girasol.
3. **Barbecho de verano en trigo (TR-01):** es condicional, según las malezas que aparezcan en otoño.
4. **Urea en girasol (GI-06):** no se hace siempre. Es variable y queda condicional.
5. **Arrancador en soja segunda:** no se usa. Al planificar se fertiliza el trigo y después se siembra la soja de segunda como doble cultivo sobre el mismo lote.
6. **Siembra de maíz diferido:** la ventana va hasta el 15 de enero. Sembrar en enero no es lo normal, pero según el año puede pasar. En 2025/26 se sembró pero el cultivo no se logró.
7. **Cultivo 7 = Pastura:** queda fuera del estimador por el momento (confirmado por Sergio el 10/12). Las pasturas no se aseguran, igual que el sorgo y la avena. Su costo de implantación se va a estimar en la futura sección de flujo de caja y requerimientos financieros, que todavía no está diseñada.
8. **La Esperanza en doble cultivo:** la cuota se divide 50% para el trigo y 50% para la soja segunda.

## Fuentes

- Órdenes de trabajo del sistema (base WC, consulta de solo lectura, 10/12/2026), campañas 2022/23 a 2026/27.
- Guía del agente agrícola: `.github/agents/05-agricultural-production-specialist.agent.md`.
- INTA, repositorio institucional (Balcarce, Pergamino, Bolívar, Cuenca del Salado, Marcos Juárez): https://repositorio.inta.gob.ar
- INTA Marcos Juárez, control cultural de plagas en soja: https://repositorio.inta.gob.ar/xmlui/bitstream/handle/20.500.12123/13559/INTA_CRCordoba_EEAMarcosJuarez_Balbi_E_Herramientas_de_control_cultural.pdf
- INTA Marcos Juárez, chinches en soja: https://www.argentina.gob.ar/sites/default/files/2025/04/inta_crcordoba_eeamarcosjuarez_balbi_e_sistema63_0.pdf
- INTA Pergamino, maíz tardío: https://argentina.gob.ar/sites/default/files/2024/11/inta_crbsasnorte_eeapergamino_evaluacion_maiz_tardio.pdf
- Maíz tardío en el sur bonaerense: https://www.argentina.gob.ar/noticias/el-maiz-tardio-se-afianza-en-el-sur-bonaerense
- CREA, producción de girasol: https://biblioteca.crea.org.ar/wp-content/uploads/2026/09/Produccion_de_girasol_2010.pdf
- INTA, roya del trigo: https://www.argentina.gob.ar/node/402329
- INTA, pulgón amarillo del sorgo: https://repositorio.inta.gob.ar/handle/20.500.12123/20306
- INTA CeRBAS, PCR 2021–2025 (Cuenca del Salado): https://www.argentina.gob.ar/sites/default/files/2024/02/pcr_cerbas_2021-2025_-_noviembre_2021.pdf
