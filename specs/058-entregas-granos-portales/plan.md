# Plan de implementación: Entregas de granos desde los portales

**Rama**: `058-entregas-granos-portales` | **Fecha**: 22/12/2026 | **Spec**: [spec.md](spec.md)

## Resumen

Los conectores de la bóveda de Cargill, Guazzaroni, Bayá Casal y Lartirigoyen suman una lectura de entregas (solo lectura). Cada entrega nueva de la campaña 2026/27 en adelante:
- se graba como renglón de `dbo.[Datos Cosecha]`, que Resultado de cultivo ya suma por `IdDestino` + `IdCampaña`;
- deja su rastro (acopiador, CTG, datos crudos del portal) en una tabla nueva `EntregasPortal`.

Las entregas nuevas aparecen en una pantalla de revisión. Hay además una pantalla de grano en acopio que compara lo entregado con lo liquidado en LPG.

## Contexto técnico

- **Lenguaje**: Python 3.13 (FastAPI) en el backend y React (Vite) en el frontend, el stack aprobado.
- **Base**: SQL Server, base WC. `connection.py` garantiza que nunca se escriba en LaHerencia.
- **Portales**: Playwright y Chrome común, igual que en la spec 042. Lartirigoyen pide reCAPTCHA y queda «requiere intervención» si la sesión venció.
- **Pruebas**: pytest con datos de portal grabados (fixtures JSON/HTML); no hace falta entrar al portal para probar.
- **Volumen**: unas 100 a 300 entregas por campaña.
- **Desconocido al planificar**: qué pantalla o endpoint de cada portal expone las entregas. Se resuelve con un relevamiento por portal (research R1), que es la primera tarea.

## Chequeo de constitución

| Principio | Cumple | Cómo |
|---|---|---|
| I. SQL Server es la fuente | Sí | Se graba en `[Datos Cosecha]` y en `EntregasPortal`, en WC |
| II. Protección de datos reales | Sí | Las escrituras van solo a WC. Antes del DDL de la tabla nueva se hace backup (el DDL no se puede simular). En los portales solo se lee |
| III. Procesos antes que tablas | Sí | Los procesos son «leer entregas → revisar» y «grano en acopio», no un ABM de la tabla |
| IV. Trazabilidad | Sí | Cada renglón de cosecha automático guarda acopiador, CTG y los datos crudos del portal |
| V. Contratos y pruebas | Sí | Los contratos están en [contracts/](contracts/); los conectores se prueban con fixtures |
| VI. Especialistas | Sí | Revisión del especialista agrícola cuando se cierre el diseño |
| VII. Simple y reversible | Sí | Hay un solo destino de datos. Deshacer una lectura borra sus renglones por `IdEntregaPortal` |
| VIII. Stack aprobado | Sí | No se suma nada nuevo |

No hay violaciones.

## Estructura

```text
backend/src/features/
  boveda/conectores/{cargill,guazzaroni,baya_casal,lartirigoyen}.py   # + leer_entregas(sesion)
  boveda/conectores/__init__.py                                       # + EntregaPortal (dataclass) en el Protocol
  entregas_granos/            # NUEVO
    repository.py             # alta/dedup en Datos Cosecha + EntregasPortal
    imputacion.py             # grano+fecha → IdCampaña, IdDestino
    acopio.py                 # entregado vs LPG
    router.py, schemas.py
backend/scripts/058_crear_entregas_portal.sql
backend/tests/features/entregas_granos/
frontend/src/features/entregas-granos/   # Revisión y Grano en acopio (menú Producción)
```

## Seguimiento de complejidad

Sin desvíos.
