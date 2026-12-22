# Contratos: 058

## Conector (Protocol de la bóveda)
`leer_entregas(sesion, desde: date) -> list[EntregaPortal]` (opcional por conector)
EntregaPortal: acopiador, ctg, nro_carta_porte, fecha, grano, kg_bruto, kg_descarga, kg_neto, planta, crudo: dict

## HTTP (/api/entregas-granos)
- `POST /lecturas` `{acopiadores?: [..]}` → 202 `{idCorrida}`. Lee los portales y graba las entregas nuevas.
- `GET /revision?estado=nueva` → `[{id, acopiador, fecha, ctg, grano, kgNeto, planta, campania, cultivo, sinImputar}]`
- `PATCH /entregas/{id}` `{idCampania?, idCultivo?}` → 200. Actualiza el renglón de cosecha.
- `POST /entregas/{id}/confirmar` → 200 · `POST /entregas/{id}/quitar` → 200
- `GET /acopio?idCampania=` → `[{acopiador, grano, kgEntregados, kgLiquidados, saldo, excedido}]`, con detalle por CTG y por LPG en `GET /acopio/detalle?acopiador=&grano=&idCampania=`

Rol SoloLectura: solo los GET.
