from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}

@dataclass(frozen=True)
class Settings:
    server_url: str = os.getenv("CENTRAL_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")
    agent_id: str = os.getenv("AGENT_ID", "")
    agent_token: str = os.getenv("AGENT_TOKEN", "")
    enrollment_code: str = os.getenv("ENROLLMENT_CODE", "")  # sent as X-Enrollment-Code when the server enforces AGENT_ENROLLMENT_SECRET
    user_id_salt: str = os.getenv("USER_ID_SALT", "")
    enroll_retry_max_seconds: int = max(5, int(os.getenv("ENROLL_RETRY_MAX_SECONDS", "300")))
    agent_version: str = os.getenv("AGENT_VERSION", "1.0.0")
    monitor_interval: int = max(10, int(os.getenv("MONITOR_INTERVAL_SECONDS", "60")))
    heartbeat_interval: int = max(15, int(os.getenv("HEARTBEAT_INTERVAL_SECONDS", "60")))
    batch_size: int = max(1, int(os.getenv("BATCH_SIZE", "100")))
    queue_path: Path = Path(os.getenv("QUEUE_DB_PATH", "./data/events.sqlite3"))
    log_path: Path = Path(os.getenv("LOG_PATH", "./logs/agent.log"))
    file_monitor_enabled: bool = _bool("FILE_MONITOR_ENABLED", False)
    file_monitor_paths: tuple[str, ...] = tuple(x.strip() for x in os.getenv("FILE_MONITOR_PATHS", "").split(",") if x.strip())
    file_monitor_exclude: tuple[str, ...] = tuple(x.strip() for x in os.getenv("FILE_MONITOR_EXCLUDE", "").split(",") if x.strip())
    tls_verify: bool = _bool("TLS_VERIFY", True)
    request_timeout: float = max(2.0, float(os.getenv("REQUEST_TIMEOUT_SECONDS", "10")))
    max_queue_events: int = max(100, int(os.getenv("MAX_QUEUE_EVENTS", "50000")))

settings = Settings()
