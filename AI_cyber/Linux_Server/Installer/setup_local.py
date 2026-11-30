#!/usr/bin/env python3
"""Create first-run local development configuration with unique secrets."""
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
server = ROOT / "Central_Server" / ".env"
admin = ROOT / "Administrator_Dashboard" / "insiderguard_admin" / ".env"
agent = ROOT / "Lab_Agent" / "InsiderGuardAI" / ".env"

def write_if_missing(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return False
    path.write_text(content, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return True

server_key = secrets.token_urlsafe(48)
admin_key = secrets.token_urlsafe(48)
admin_password = secrets.token_urlsafe(18)
enrollment = secrets.token_urlsafe(24)
user_salt = secrets.token_hex(32)

made_server = write_if_missing(server, f"""APP_NAME=InsiderGuard AI Central Server
DATABASE_URL=sqlite:///./data/insiderguard.db
SECRET_KEY={server_key}
ADMIN_BOOTSTRAP_USERNAME=admin
ADMIN_BOOTSTRAP_PASSWORD={admin_password}
CORS_ORIGINS=http://127.0.0.1:8501
AGENT_ENROLLMENT_SECRET={enrollment}
HEARTBEAT_OFFLINE_SECONDS=180
ALERT_MIN_SCORE=35
LOG_LEVEL=INFO
""")
made_admin = write_if_missing(admin, f"""IG_BACKEND_MODE=central
IG_API_URL=http://127.0.0.1:8000
IG_SECRET_KEY={admin_key}
IG_TOKEN_MINUTES=30
IG_CORS_ORIGINS=http://127.0.0.1:8501
""")
made_agent = write_if_missing(agent, f"""CENTRAL_SERVER_URL=http://127.0.0.1:8000
ENROLLMENT_CODE={enrollment}
USER_ID_SALT={user_salt}
MONITOR_INTERVAL_SECONDS=60
HEARTBEAT_INTERVAL_SECONDS=60
BATCH_SIZE=100
FILE_MONITOR_ENABLED=false
TLS_VERIFY=true
""")

print("InsiderGuard AI local configuration")
print(f"Server .env: {'created' if made_server else 'already exists; left unchanged'}")
print(f"Dashboard .env: {'created' if made_admin else 'already exists; left unchanged'}")
print(f"Agent .env: {'created' if made_agent else 'already exists; left unchanged'}")
if made_server:
    print(f"\nINITIAL ADMIN USERNAME: admin\nINITIAL ADMIN PASSWORD: {admin_password}")
    print("Save this password securely. It is not printed again if the .env already exists.")
if made_server or made_agent:
    print(f"\nAGENT ENROLLMENT CODE: {enrollment if made_server else '(already configured; see Central_Server/.env)'}")
print("Development uses localhost HTTP only. Use HTTPS and TLS verification for deployment.")
