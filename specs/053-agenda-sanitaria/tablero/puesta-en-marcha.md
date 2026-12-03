# Puesta en marcha e integración · Tablero de Sanidad (053 · TB01–TB10)

Documento preparado el 03/12/2026 sobre `feat/053-agenda-sanitaria` (base verificada `e06f1b6`, 10/10 tareas TB cerradas, piloto Android Web Push confirmado). No aplica migraciones, no integra ramas ni despliega; deja el procedimiento listo para autorización de Sergio.

---

## 1. Ensayo de integración contra `origin/main`

- **Referencia remota:** `origin/main` en `3aeb522` (1 commit por delante del ancestro común `feb48d5`); `feat/053-agenda-sanitaria` está 17 commits por delante.
- **Resultado en worktree aislado (`git merge --no-commit --no-ff`):**
  - **Código (`backend/`, `frontend/`, `specs/053-agenda-sanitaria/`):** **0 conflictos**.
  - **Único conflicto (solo documentación):** `auditoria/ESTADO_AUDITORIA.md` (líneas 317–324). `origin/main` (`3aeb522`) ya ejecutó y registró la reproducción de TEC-011 en `LaHerenciaCodexTEC011Dec02b`, superando el recordatorio previo de la rama sanitaria. **Resolución al integrar:** conservar el bloque de `origin/main`.
- **Verificaciones sobre el árbol integrado:**
  - Regresiones aisladas de Ganadería y permisos (`pytest tests/ganaderia tests/test_auth_roles_campo.py -q`): **293 aprobadas, 21 omitidas (LocalDB), 0 fallos**.
  - Frontend (`npx tsc --noEmit` + `npm run build`): **compilación exitosa (68 páginas)**.
- **Defecto real detectado y corregido durante la preparación (`frontend/src/services/apiClient.ts`):**
  - `launcher/LaHerencia.ps1` escribe `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` en `frontend/.env.local`. Antes de la corrección, si el frontend se compilaba con ese `.env.local`, el celular remoto ignoraba `window.location.origin` y apuntaba a `http://127.0.0.1:8000` (Mixed Content / sin conexión).
  - Corregido considerando local tanto `localhost` como `127.0.0.1`, de modo que cualquier acceso desde un host remoto usa siempre `window.location.origin` (`/api/*` vía rewrite de Next.js) y el uso local en la PC conserva `http://127.0.0.1:8000`. Verificado con `npx tsc --noEmit`.

---

## 2. Verificación en base desechable (estado actual de `WC` sin TB07)

Según el registro de avance, `WC` ya tiene aplicadas las migraciones de **052**, **053** (`GanTarea*`), **TB05** (`GanJornada*`), **TB06** (`GanPlantilla*`) y **TB09** (`GanNotificacion*`), y todavía **falta TB07** (`dbo.GanMuestraDiagnostica`).

En una instancia LocalDB desechable (`LaHerencia053PreTB07Dec03`, eliminada al finalizar) con ese esquema exacto se comprobó:
- `GET /api/ganaderia/sanidad/tablero` → **200 OK** (degrada sin errores ni avisos rotos).
- `GET /api/ganaderia/agenda`, `/sanidad/plantillas`, `/sanidad/presupuesto`, `/notificaciones/push/config`, `/sanidad/muestras` → **200 OK**.
- `notificaciones.ciclo_despacho_push(...)` → **`activo: True`**, sin errores.
- **Qué falla si falta TB07:** únicamente las escrituras de muestras diagnósticas (`POST /sanidad/jornadas/{id}/muestras`, `/muestras/{id}/resultado`, `/muestras/{id}/revisar`), porque intentan operar sobre `dbo.GanMuestraDiagnostica`.

**Conclusión:** el sistema no se rompe si el código se despliega antes de TB07, pero aplicar TB07 **antes** del despliegue garantiza operación completa sin errores desde el primer minuto y sin afectar ninguna tabla existente (DDL 100 % aditivo).

---

## 3. Orden seguro de puesta en marcha

> No reaplicar 053, TB05, TB06 ni TB09 en `WC` (ya están aplicadas con respaldo verificado).

1. **Aplicar únicamente el DDL de TB07 en `WC` (con respaldo verificado):**
   - Desde `backend/`:
     `python -m scripts.ganaderia_tablero_muestras_20261202 --aplicar`
   - El script ejecuta automáticamente `_backup()` (`BACKUP DATABASE [WC] ... WITH CHECKSUM` + `RESTORE VERIFYONLY` fuera de Git) antes de crear `dbo.GanMuestraDiagnostica`. Modifica 0 filas existentes.
2. **Integrar `feat/053-agenda-sanitaria` en `main`:**
   - Hacer merge en `main` resolviendo el único conflicto en `auditoria/ESTADO_AUDITORIA.md` conservando la entrada más reciente de `origin/main` (TEC-011 reproducido).
3. **Recompilar y reiniciar servicios locales:**
   - Ejecutar `launcher/LaHerencia.ps1 -Reiniciar` (o compilación de producción + reinicio de backend y frontend).
   - Conservar `%LOCALAPPDATA%\LaHerencia\webpush_vapid.json` fuera de Git (no regenerar claves VAPID).
4. **Comprobaciones posteriores al despliegue:**
   - `GET http://127.0.0.1:8000/health` → `{"status":"ok"}`.
   - En `WC` (solo lectura): verificar `OBJECT_ID('dbo.GanMuestraDiagnostica') IS NOT NULL`.
   - Abrir `/ganaderia/sanidad/tablero` en PC y en el celular (cuando haya URL HTTPS definitiva): confirmar carga del Tablero, botón de avisos en celular disponible (`push/config` con `disponible: true`) y ausencia de errores en consola.

### Reversión
- **Esquema TB07:** ante error durante `--aplicar`, SQL Server revierte la transacción automáticamente. Si se desea retirar luego y no hay muestras cargadas: `python -m scripts.ganaderia_tablero_muestras_20261202 --revertir` (bloquea la reversión si ya existen filas). Si hubiera datos y se requiriera volver al punto previo, restaurar el `.bak` verificado del paso 1 con autorización explícita de Sergio.
- **Código:** `git revert -m 1 <hash-del-merge>` en `main` y `launcher/LaHerencia.ps1 -Reiniciar`. Las tablas aditivas de TB07/TB09 no impiden que la versión previa de `main` siga funcionando.

---

## 4. Infraestructura disponible y propuesta de URL HTTPS estable para el celular

### Relevamiento actual de la PC
- **Instalado hoy:** `ngrok` (autenticado, usado en el piloto), `ssh`.
- **No instalados hoy:** `cloudflared`, `tailscale`, `caddy`, `nginx`.
- **Restricción operativa importante de `launcher/LaHerencia.ps1`:** hoy apaga backend y frontend a los 10 minutos de inactividad o a los 8 segundos de cerrar la última pestaña en la PC. Para uso real desde el celular y despacho continuo de Web Push, al pasar a producción convendrá correr backend + frontend + túnel en modo residente (sin autoapagado mientras la PC esté encendida).

### Opciones para URL HTTPS estable (sin cambios DNS hechos en este tramo)
1. **Opción A (Recomendada si tenés dominio propio o subdominio): Cloudflare Tunnel (`cloudflared`)**
   - Ejemplo: `https://sanidad.<tu-dominio>` apuntando a `http://127.0.0.1:3000`.
   - Ventajas: HTTPS automático y gratuito, sin pantalla intermedia de aviso, sin abrir puertos en el router y corre como servicio de Windows.
2. **Opción B (Alternativa privada sin exposición pública): Tailscale + `tailscale serve` HTTPS**
   - Ejemplo: `https://<nombre-pc>.<tailnet>.ts.net` apuntando a `http://127.0.0.1:3000`.
   - Ventajas: accesible solo desde tus dispositivos autorizados (PC y celular), certificado TLS válido para Web Push, sin tocar DNS público. Requiere instalar Tailscale en PC y celular.
3. **Opción C (Mínimo cambio hoy, ya instalado): `ngrok` con dominio estático**
   - Ejemplo: `https://<subdominio-fijo>.ngrok-free.app` (1 dominio estático gratuito por cuenta) apuntando a `http://127.0.0.1:3000`.
   - Desventaja en plan gratuito: muestra la pantalla intermedia *«Visit Site»* en la primera visita del navegador (en plan pago desaparece).

### Sesión y API en el mismo origen
- En cualquiera de las tres opciones, el túnel HTTPS apunta **solo al frontend (`http://127.0.0.1:3000`)**.
- `frontend/next.config.mjs` redirige `/api/:path*` → `http://127.0.0.1:8000/api/:path*`.
- `frontend/src/services/apiClient.ts` detecta cualquier host remoto y usa `window.location.origin` (incluso si `.env.local` contiene `http://127.0.0.1:8000`).
- Resultado: la cookie `la_herencia_session` (`HttpOnly`, `SameSite=Lax`) viaja en el mismo origen HTTPS, sin Mixed Content ni CORS abierto.

---

## 5. Qué pasa con Web Push al cambiar del túnel temporal al dominio definitivo

- **Sí, hay que activar Web Push una sola vez en el dominio definitivo.** El navegador asocia el Service Worker, el permiso de notificaciones y la suscripción Push al **origen exacto** (`https://<dominio>`). Al pasar de la URL temporal de ngrok al dominio estable, Chrome lo trata como un sitio nuevo.
- **Acción concreta desde tu celular (una sola vez, ~30 segundos):**
  1. Abrí la URL HTTPS definitiva del **Tablero de Sanidad** en Chrome (Android).
  2. Iniciá sesión con tu usuario **Sergio**.
  3. Tocá **«Activar avisos en este celular»** y aceptá el permiso de notificaciones.
- No hace falta regenerar las claves VAPID ni volver a migrar tablas. La suscripción del túnel temporal anterior puede dejarse expirar o desactivarse sin impacto.

---

## 6. Pendiente fuera de este tramo

- **Validación del plan sanitario 2027 (decisión de Sergio, 03/12/2026):** el plan sanitario 2027 se valida internamente entre Sergio y el agente **Veterinario**, **sin intervención de Miguel** por el momento (dosis, categorías, vacunas y fechas clínicas marcadas «A confirmar» en `spec-tablero.md`), junto con el calendario oficial 2027 de Bolívar cuando se publique.
