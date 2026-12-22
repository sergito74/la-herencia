param([switch]$Stop, [switch]$Watch, [switch]$NoBrowser, [switch]$Dev, [switch]$Reiniciar, [switch]$AutoApagado, [switch]$Residente, [switch]$Forzar)

$ErrorActionPreference = 'Stop'
$Root      = Split-Path -Parent $PSScriptRoot
$Backend   = Join-Path $Root 'backend'
$Frontend  = Join-Path $Root 'frontend'
$Python    = Join-Path $Backend '.venv\Scripts\python.exe'
$RunDir    = Join-Path $PSScriptRoot '.run'
$PidFile   = Join-Path $RunDir 'pids.json'
$ApiPort   = 8000
$WebPort   = 3000
# Todo el sistema (pagina abierta, API, sondeos) usa 127.0.0.1 de punta a
# punta: en esta PC resolver "localhost" agrega ~2 s por request, y ademas
# si la pagina se abre en un host y la API responde en otro, son origenes
# distintos para el navegador y la cookie de sesion de uno no se manda al
# otro (bug real, 2026-09-24: login parecia "no traer datos" en todo el
# sistema porque cada request volvia 401 sin que se notara).
$WebUrl    = "http://127.0.0.1:$WebPort"
$WebProbe  = "http://127.0.0.1:$WebPort"
$ApiHealth = "http://127.0.0.1:$ApiPort/health"
$ApiSesion = "http://127.0.0.1:$ApiPort/api/sesion"
$Splash    = Join-Path $PSScriptRoot 'splash.html'

# 22/12/2026 (Sergio): modo residente FIJO por defecto, para entrar siempre desde el celular. -AutoApagado vuelve al
# apagado automatico (al cerrar la pestana o tras 10 min sin uso). -Residente queda por compatibilidad.
# (historial) 11/12/2026 habia vuelto el apagado automatico por defecto.
if ($Residente) { $AutoApagado = $false }
# (historial) Modo residente por defecto (03/12/2026): los servidores quedan activos en segundo
# plano para atender el acceso HTTPS por Tailscale desde el celular y el despachador
# de avisos Web Push aunque se cierre el navegador en la PC. Pasar -AutoApagado para
# restaurar el apagado automatico por inactividad (10 min) o cierre de pestanas.
$IdleLimitS       = 600
$CloseGraceS      = 8
$NeverOpenedGraceS = 120

New-Item -ItemType Directory -Force $RunDir | Out-Null

function Show-Msg($text, $icon = 'Information') {
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($text, 'La Herencia', 'OK', $icon)
}

# Consultar los puertos en escucha es instantaneo; sondear un puerto cerrado
# con HTTP tarda ~2 s en Windows (reintento de SYN).
function Test-PortBusy($port) {
    [bool]([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
        Where-Object { $_.Port -eq $port })
}

function Test-Url($url) {
    if (-not (Test-PortBusy ([uri]$url).Port)) { return $false }
    try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 10).StatusCode -lt 500 } catch { $false }
}

function Stop-Watchers {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object { $_.CommandLine -match 'LaHerencia\.ps1.*-Watch' -and $_.ProcessId -ne $PID } |
        ForEach-Object { Stop-Tree $_.ProcessId }
}

function Stop-Tree($procId) {
    if ($procId) { & cmd.exe /c "taskkill /PID $procId /T /F >nul 2>&1" }
}

function Stop-Port($port) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Tree $_.OwningProcess }
}

# 04/11/2026: cerrar por puerto no alcanzaba. Windows a veces informa el dueño del puerto como PID 0, y justo despues
# de cerrar el servidor el puerto sigue figurando ocupado unos segundos: el lanzador creia que el backend seguia
# arriba y no lo arrancaba, o el frontend nuevo chocaba con el viejo (EADDRINUSE) y se salteaba la recompilacion.
# Ahora se cierra tambien por linea de comando y se espera a que el puerto quede libre.
$PatronServidor = @{
    $ApiPort = { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*uvicorn src.main:app*' }
    $WebPort = { ($_.Name -eq 'node.exe' -and $_.CommandLine -like '*LaHerenciarontend*next*') -or
                 ($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*npm run * --port*') }
}

function Stop-Servidor($port) {
    Stop-Port $port
    $filtro = $PatronServidor[$port]
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object $filtro |
        ForEach-Object { Stop-Tree $_.ProcessId }
    if (-not (Wait-Until { -not (Test-PortBusy $port) } 30)) {
        Write-Output "El puerto $port sigue ocupado despues de cerrar el servidor."
    }
}

function Wait-Until($test, $seconds) {
    $limit = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $limit) {
        if (& $test) { return $true }
        Start-Sleep -Milliseconds 200
    }
    $false
}

# 11/12/2026: los servidores de la tarea de arranque corren en otra sesion de Windows y desde el escritorio no se
# pueden matar ("Acceso denegado"). Primero se le pide al backend que se cierre solo (y cierre el frontend), con la
# clave que deja en .run al arrancar; lo que quede se cierra como antes.
function Request-Apagado {
    $archivo = Join-Path $RunDir 'apagar.clave'
    if (-not (Test-Path $archivo)) { return }
    try {
        Invoke-RestMethod "$ApiSesion/apagar" -Method Post -TimeoutSec 10 `
            -Headers @{ 'X-Clave-Apagado' = (Get-Content $archivo -Raw).Trim() } | Out-Null
        Wait-Until { -not (Test-PortBusy $ApiPort) -and -not (Test-PortBusy $WebPort) } 30 | Out-Null
    } catch { }
}

# 18/12/2026 (Sergio): no se cierra ni se reinicia mientras se sincronizan cuentas (quedaban cuentas a medias).
# Se espera hasta 30 minutos; -Forzar no espera.
function Test-Sincronizando {
    try { return [bool](Invoke-RestMethod "$ApiSesion/estado" -TimeoutSec 5).sincronizando } catch { return $false }
}

function Wait-SinSincronizar {
    if ($Forzar -or -not (Test-PortBusy $ApiPort)) { return }
    $limite = (Get-Date).AddMinutes(30)
    $avisado = $false
    while ((Test-Sincronizando) -and (Get-Date) -lt $limite) {
        if (-not $avisado) { Write-Output "Se estan sincronizando cuentas: se espera a que terminen para cerrar."; $avisado = $true }
        Start-Sleep -Seconds 10
    }
}

function Stop-All {
    Wait-SinSincronizar
    Request-Apagado
    Stop-Watchers
    if (Test-Path $PidFile) {
        $p = Get-Content $PidFile -Raw | ConvertFrom-Json
        Stop-Tree $p.backend
        Stop-Tree $p.frontend
        if ($p.watcher -ne $PID) { Stop-Tree $p.watcher }
        Remove-Item $PidFile -Force
    }
    # Hijos que puedan haber sobrevivido (workers de next dev, servidores sin PID visible).
    Stop-Servidor $ApiPort
    Stop-Servidor $WebPort
}

if ($Stop) { Stop-All; exit 0 }

if ($Watch) {
    $fallas = 0
    $visto = $false
    while ($true) {
        Start-Sleep -Seconds 2
        try {
            $e = Invoke-RestMethod "$ApiSesion/estado" -TimeoutSec 5
            $fallas = 0
            $visto = $true
        } catch {
            # Solo cuenta si alguna vez vio al backend arriba: durante el arranque
            # todavia no responde y eso no significa que se haya caido.
            if ($visto -and ++$fallas -eq 3) {
                Write-Output "$(Get-Date -Format o) API sin respuesta; se conserva el proceso para no interrumpir trabajo."
            }
            continue
        }
        if ($e.sincronizando) { continue }  # 18/12/2026: nunca se apaga a mitad de una sincronizacion
        $grace = if ($e.huboPestana) { $CloseGraceS } else { $NeverOpenedGraceS }
        if ($e.segundosSinActividad -ge $IdleLimitS -or
            ($e.pestanasAbiertas -eq 0 -and $e.segundosSinPestanas -ge $grace)) {
            Write-Output "$(Get-Date -Format o) Apagado por inactividad/cierre de pestanas."
            Stop-All
            exit 0
        }
    }
}

if (-not (Test-Path $Python)) {
    Show-Msg "No se encontro el entorno Python del backend:`n$Python`n`nCrealo con: python -m venv backend\.venv && backend\.venv\Scripts\pip install -r backend\requirements.txt" 'Error'
    exit 1
}
if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
    Show-Msg "Faltan las dependencias del frontend.`n`nEjecuta 'npm install' en:`n$Frontend" 'Error'
    exit 1
}

# .env.local no se versiona (cada instalacion tiene el suyo) y a veces
# termina con "localhost" en vez de "127.0.0.1" (reinstalado, copiado a
# mano, etc). Resolver "localhost" en esta PC agrega ~2s a cada request
# del navegador y hace que el sistema entero se sienta colgado. Se
# autocorrige en cada arranque para que ese error no dependa de que
# alguien se acuerde.
$EnvLocal = Join-Path $Frontend '.env.local'
$ApiUrlLine = "NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:$ApiPort"
if (-not (Test-Path $EnvLocal) -or (Get-Content $EnvLocal -Raw) -match 'localhost') {
    Set-Content -Path $EnvLocal -Value $ApiUrlLine -Encoding utf8
}

# --- Servidores desactualizados ---
# Si el sistema ya estaba abierto, antes se reutilizaban los servidores que estaban corriendo aunque el codigo
# hubiera cambiado: el backend viejo seguia en memoria con la version anterior y los reinicios no cambiaban nada
# (bug real, 2026-10-07: se reabrio 3 veces y seguia la version vieja). Ahora, si el codigo es mas nuevo que el
# servidor que esta corriendo, se detiene ese servidor y arranca uno nuevo.
function Get-ListenerStart($port) {
    # netstat tarda ~0,1 s; Get-NetTCPConnection tarda ~1,3 s en cada llamada y haria lento cada arranque.
    if (-not (Test-PortBusy $port)) { return $null }
    $linea = netstat -ano -p tcp | Select-String -Pattern ":$port\s+\S+\s+LISTENING\s+(\d+)" | Select-Object -First 1
    if (-not $linea) { return $null }
    $pr = Get-Process -Id ([int]$linea.Matches[0].Groups[1].Value) -ErrorAction SilentlyContinue
    if ($pr) { return $pr.StartTime }
    return $null
}

function Get-NewestWrite($dir, $exts) {
    $f = Get-ChildItem $dir -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { $exts -contains $_.Extension -and $_.FullName -notmatch '__pycache__|node_modules|\\.next\\|\\.venv\\' } |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($f) { return $f.LastWriteTime }
    return $null
}

$reinicioServidores = $false
if ($Reiniciar) {
    # Reinicio pedido a mano (o por Claude) con la pantalla abierta: todo de cero, recompilando si hace falta.
    Write-Output "Reinicio completo pedido."
    Wait-SinSincronizar
    Stop-Servidor $ApiPort
    Stop-Servidor $WebPort
    $reinicioServidores = $true
}
$apiDesde = Get-ListenerStart $ApiPort
if ($apiDesde) {
    $codigoApi = Get-NewestWrite (Join-Path $Backend 'src') @('.py')
    if ($codigoApi -and $codigoApi -gt $apiDesde) {
        Write-Output "Backend desactualizado (codigo $codigoApi, servidor desde $apiDesde): se reinicia."
        Wait-SinSincronizar
        Stop-Servidor $ApiPort
        $reinicioServidores = $true
    }
}
$webDesde = Get-ListenerStart $WebPort
# 03/11/2026: netstat mostraba el puerto 3000 con PID 0 (un "next start" del dia anterior) y el frontend nuevo no
# podia arrancar (EADDRINUSE) mientras se seguia viendo la version vieja. Si no se ve el dueño del puerto, se busca el
# proceso de La Herencia por su linea de comando.
$webViejo = $null
if (-not $webDesde -and (Test-PortBusy $WebPort)) {
    $webViejo = Get-CimInstance Win32_Process -Filter "name='node.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*LaHerencia\frontend*next*' } | Select-Object -First 1
    if ($webViejo) { $webDesde = $webViejo.CreationDate }
}
if ($webDesde -and -not $Dev) {
    $idCompilacion = Join-Path $Frontend '.next/BUILD_ID'
    $codigoWeb = Get-NewestWrite (Join-Path $Frontend 'src') @('.ts', '.tsx', '.css', '.js')
    $compilado = $null
    if (Test-Path $idCompilacion) { $compilado = (Get-Item $idCompilacion).LastWriteTime }
    if (($compilado -and $compilado -gt $webDesde) -or ($codigoWeb -and (-not $compilado -or $codigoWeb -gt $compilado))) {
        Write-Output "Frontend desactualizado: se reinicia (se recompila si hace falta)."
        if ($webViejo) { Stop-Tree $webViejo.ProcessId }
        Stop-Servidor $WebPort
        $reinicioServidores = $true
    }
}
if ($reinicioServidores) {
    Stop-Watchers
    Start-Sleep -Seconds 2
}

$WebMode = if ($Dev) { 'dev' } else { 'start' }
# Produccion por defecto ("npm run start" sobre el build ya compilado): es
# notablemente mas rapido que "next dev" (que compila cada pagina la primera
# vez que se visita) para el uso diario. El riesgo de esto es servir una
# version vieja si el codigo cambio y nadie corrio el build a mano -- por
# eso, en vez de resignar velocidad pasando a dev por defecto (lo que se
# probo y resulto inaceptablemente lento, 2026-09-24), se reconstruye sola
# cuando hace falta: si falta el build o el codigo fuente es mas nuevo que
# el build existente. Usar -Dev solo para iterar sobre el frontend.
if (-not $Dev -and -not (Test-PortBusy $WebPort)) {
    $buildId = Join-Path $Frontend '.next/BUILD_ID'
    $desactualizado = $true
    if (Test-Path $buildId) {
        $buildTime = (Get-Item $buildId).LastWriteTimeUtc
        $fuenteMasNueva = Get-ChildItem (Join-Path $Frontend 'src') -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTimeUtc -gt $buildTime } | Select-Object -First 1
        $desactualizado = [bool]$fuenteMasNueva
    }
    if ($desactualizado) {
        if (-not $NoBrowser) { Start-Process $Splash }
        $buildProc = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'npm run build' `
            -WorkingDirectory $Frontend -WindowStyle Hidden -PassThru -Wait `
            -RedirectStandardOutput (Join-Path $RunDir 'build.log') `
            -RedirectStandardError  (Join-Path $RunDir 'build.err.log')
        if ($buildProc.ExitCode -ne 0 -or -not (Test-Path $buildId)) {
            Show-Msg "Fallo la compilacion del frontend.`nRevisa: $RunDir\build.err.log" 'Error'
            exit 1
        }
    }
}

$listo = (Test-Url $ApiHealth) -and (Test-Url $WebProbe)
# Arranque desde cero: un vigilante de una sesion anterior podria apagar lo nuevo.
if (-not $listo) { Stop-Watchers }
if (-not $listo -and -not $NoBrowser) { Start-Process $Splash }

$pids = @{ backend = $null; frontend = $null; watcher = $null }
if (Test-Path $PidFile) {
    $old = Get-Content $PidFile -Raw | ConvertFrom-Json
    $pids.backend = $old.backend; $pids.frontend = $old.frontend; $pids.watcher = $old.watcher
}

# --- Cotizaciones (dolar BNA e indice novillo) ---
# Una vez por dia, en segundo plano y sin bloquear el arranque: completa las
# tablas de WC hasta ayer desde sus fuentes (errepar, Mercado Agroganadero).
# Sin internet falla en silencio; se reintenta en la proxima apertura.
$CotStamp = Join-Path $RunDir 'cotizaciones.ok'
$cotHoy = (Test-Path $CotStamp) -and ((Get-Item $CotStamp).LastWriteTime.Date -eq (Get-Date).Date)
if (-not $cotHoy) {
    Start-Process -FilePath 'cmd.exe' `
        -ArgumentList '/c', "`"$Python`" -m scripts.cotizaciones_dolar_novillo && type nul > `"$CotStamp`"" `
        -WorkingDirectory $Backend -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $RunDir 'cotizaciones.log') `
        -RedirectStandardError  (Join-Path $RunDir 'cotizaciones.err.log') | Out-Null
}

# --- Backend ---
# Puerto ocupado pero sin responder (servidor trabado o a medio cerrar): se cierra y se arranca uno nuevo.
if ((Test-PortBusy $ApiPort) -and -not (Test-Url $ApiHealth)) { Stop-Servidor $ApiPort }
if (-not (Test-PortBusy $ApiPort)) {
    $p = Start-Process -FilePath $Python `
        -ArgumentList '-m', 'uvicorn', 'src.main:app', '--host', '127.0.0.1', '--port', $ApiPort `
        -WorkingDirectory $Backend -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $RunDir 'backend.log') `
        -RedirectStandardError  (Join-Path $RunDir 'backend.err.log')
    $pids.backend = $p.Id
}

# --- Frontend ---
if ((Test-PortBusy $WebPort) -and -not (Test-Url $WebProbe)) { Stop-Servidor $WebPort }
if (-not (Test-PortBusy $WebPort)) {
    $p = Start-Process -FilePath 'cmd.exe' `
        -ArgumentList '/c', "npm run $WebMode -- --port", $WebPort `
        -WorkingDirectory $Frontend -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $RunDir 'frontend.log') `
        -RedirectStandardError  (Join-Path $RunDir 'frontend.err.log')
    $pids.frontend = $p.Id
}

$pids | ConvertTo-Json | Set-Content $PidFile

if (-not (Wait-Until { Test-Url $ApiHealth } 60)) {
    Show-Msg "El backend no arranco a tiempo.`nRevisa: $RunDir\backend.err.log" 'Error'
    exit 1
}
if (-not (Wait-Until { Test-Url $WebProbe } 120)) {
    Show-Msg "El frontend no arranco a tiempo.`nRevisa: $RunDir\frontend.err.log" 'Error'
    exit 1
}

if ($AutoApagado) {
    # Plazos de apagado desde cero, recien ahora que todo responde.
    Invoke-RestMethod "$ApiSesion/inicio" -Method Post | Out-Null

    if (-not ($pids.watcher -and (Get-Process -Id $pids.watcher -ErrorAction SilentlyContinue))) {
        $w = Start-Process -FilePath 'powershell.exe' `
            -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$PSCommandPath`"", '-Watch' `
            -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $RunDir 'watcher.log') `
            -RedirectStandardError  (Join-Path $RunDir 'watcher.err.log')
        $pids.watcher = $w.Id
        $pids | ConvertTo-Json | Set-Content $PidFile
    }
} else {
    # Modo residente: asegurar que no quede ningun vigilante anterior que apague los servidores.
    Stop-Watchers
    if ($pids.watcher) {
        $pids.watcher = $null
        $pids | ConvertTo-Json | Set-Content $PidFile
    }
}

if ($listo -and -not $NoBrowser) { Start-Process $WebUrl }
