$ErrorActionPreference = "Stop"
if (!(Test-Path ".venv")) { py -3 -m venv .venv }
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (!(Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Edit .env (SECRET_KEY and ADMIN_BOOTSTRAP_PASSWORD), then run this script again."
  exit 0
}
uvicorn app.main:app --host 127.0.0.1 --port 8000
