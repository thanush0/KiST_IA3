# Run in an elevated PowerShell. Stops and removes the scheduled task created by install.py, then deletes the install folder.
$Target = Join-Path $env:ProgramFiles 'InsiderGuard\LabAgent'
schtasks /End /TN InsiderGuardLabAgent 2>$null | Out-Null
schtasks /Delete /TN InsiderGuardLabAgent /F 2>$null | Out-Null
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*$Target*main.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
Write-Host 'Agent stopped and removed. The local event queue lived under the install folder and was deleted with it.'
