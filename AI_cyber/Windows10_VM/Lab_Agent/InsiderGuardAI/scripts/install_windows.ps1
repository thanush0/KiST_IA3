# Run in an ELEVATED PowerShell from the extracted package. Prefer: py -3 install.py  (it also registers the startup task).
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Target = Join-Path $env:ProgramFiles 'InsiderGuard\LabAgent'
New-Item -ItemType Directory -Force -Path $Target | Out-Null
Get-ChildItem -Path $Root -Force | Where-Object { $_.Name -notin @('.env','.venv','data','logs','__pycache__','.pytest_cache') } |
    ForEach-Object { Copy-Item -Path $_.FullName -Destination $Target -Recurse -Force }
py -3 -m venv (Join-Path $Target '.venv')
& (Join-Path $Target '.venv\Scripts\python.exe') -m pip install -r (Join-Path $Target 'requirements.txt')
Write-Host "Files installed to $Target. Create $Target\.env from .env.example (set CENTRAL_SERVER_URL, ENROLLMENT_CODE, USER_ID_SALT), then register the startup task with: py -3 install.py"
