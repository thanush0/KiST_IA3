$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
python (Join-Path $Root 'Installer/setup_local.py')
function Import-EnvFile($Path) {
  Get-Content $Path | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
      $parts = $line.Split('=', 2)
      [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), 'Process')
    }
  }
}
Import-EnvFile (Join-Path $Root 'Central_Server/.env')
Import-EnvFile (Join-Path $Root 'Administrator_Dashboard/insiderguard_admin/.env')
$ServerDir = Join-Path $Root 'Central_Server'
$AdminDir = Join-Path $Root 'Administrator_Dashboard/insiderguard_admin'
$server = Start-Process -FilePath 'python' -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8000' -WorkingDirectory $ServerDir -PassThru -NoNewWindow
try {
  $ready = $false
  for ($i=0; $i -lt 40; $i++) {
    try { Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 1 | Out-Null; $ready=$true; break } catch { Start-Sleep -Milliseconds 500 }
  }
  if (-not $ready) { throw 'Central Server did not become healthy on port 8000.' }
  Write-Host 'Central Server: http://127.0.0.1:8000'
  Write-Host 'Admin Dashboard: http://127.0.0.1:8501'
  Push-Location $AdminDir
  try { python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 } finally { Pop-Location }
} finally {
  if ($server -and -not $server.HasExited) { Stop-Process -Id $server.Id -Force }
}
