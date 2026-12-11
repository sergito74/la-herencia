# Crea la tarea programada que arranca La Herencia al prender la PC, sin esperar el inicio de sesion
# (para usarlo desde el celular por Tailscale despues de un reinicio). Ejecutar UNA vez como administrador.
# Si el sistema ya esta corriendo (acceso directo de Inicio), el lanzador reutiliza los servidores.
$usuario = "$env:USERDOMAIN\$env:USERNAME"
$accion = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\dev\LaHerencia\launcher\LaHerencia.ps1" -NoBrowser' `
    -WorkingDirectory "C:\dev\LaHerencia\launcher"
$disparador = New-ScheduledTaskTrigger -AtStartup
$disparador.Delay = "PT1M"
$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType S4U -RunLevel Limited
$opciones = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
Register-ScheduledTask -TaskName "La Herencia - arranque" -Action $accion -Trigger $disparador `
    -Principal $principal -Settings $opciones -Force | Select-Object TaskName, State
Write-Host "Listo: La Herencia va a arrancar sola al prender la PC."
