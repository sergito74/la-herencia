# Validación del módulo 052

## Etapa 2 · Base (T043–T049) · 27/11/2026 · Claude Code, pendiente de verificación de Codex (T090)

**Versión:** `main` sobre `25d50b8` (commit de este tramo: ver `git log`). Solo datos sintéticos en la instancia LocalDB privada `LaHerencia052E2`, con archivos en `%TEMP%\laherencia-localdb-052-LaHerencia052E2`. No se aplicó nada en WC: el DDL y los roles se aplican en T088, con backup.

**Comandos** (desde `backend/`):

```
python -m pytest -q tests/test_db_connection.py tests/test_auth_roles_campo.py tests/ganaderia
$env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"; python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py
python -m pytest -q --ignore=tests/localdb
```

**Resultados:**
- La suite completa da 1.723 aprobadas, 2 saltadas y 1 fallida.
- La falla es previa y ajena al tramo: `test_aplicaciones_pago_sugerencia::test_sugerir_sin_contacto_conocido_devuelve_vacio` consulta WC real y a la base le falta la columna `Fundamento` (migración de `70f8731` sin aplicar). Falla igual sin estos cambios.
- La prueba de LocalDB da 2 aprobadas.

| Requisito / tarea | Verificación | Estado |
|---|---|---|
| T045 DDL E2 | Dos corridas seguidas sin error ni duplicados; restricciones de estado, una valuación vigente por ejercicio y huella única de la fuente (LocalDB) | Verificado |
| T046 / FR-024 bloqueo | Recursos permitidos y rechazados (ejercicio como entero; texto, booleano y fuera de rango rechazados) | Verificado (unitario) |
| T046 · reutilización de la conexión | Es el mismo mecanismo que `bank_statement_import_transaction`, probado con dos sesiones reales en la 013 (`tests/localdb/test_carga_resumenes_013_localdb.py`) | Indirecto: se repite con datos de Ganadería en T062 y T075 |
| T047 / FR-025 fechas | Día calendario, fecha inválida → None, rango `<` día siguiente, 31/12/9999 sin límite | Verificado |
| T048 / FR-026 importaciones | Huella por contenido, emparejamiento uno a uno, fundamento por fila, respuesta original con `reprocesado` | Verificado (unitario); con SQL real en T072 |
| T049 / FR-017 roles | Campo y Veterinario solo en su área; Campo recibe 403 en Compras; Lectura sigue sin escribir; Administrador sin cambios (14 casos más 2 por API) | Verificado |

**Cobertura del tramo:** 6 de 6 tareas con verificación propia; 1 (la reutilización de la conexión) verificada en forma indirecta.

**Limitaciones:**
- El middleware corta a Campo y Veterinario por prefijo de ruta. Los endpoints de Ganadería que hoy exigen administrador (`exigir_admin`, p. ej. `POST /recuentos`) se habilitan para Campo en T073 y T083.
