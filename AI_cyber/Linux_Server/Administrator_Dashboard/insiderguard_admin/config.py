"""Environment-based configuration. No secrets are hardcoded."""
import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str | None
    token_minutes: int
    cors_origins: list
    model_path: str
    api_url: str
    login_max_attempts: int
    login_window_seconds: int
    backend_mode: str = "standalone"


def get_settings() -> Settings:
    """Read settings at call time so tests/deployments can override env vars."""
    return Settings(
        database_url=os.getenv("IG_DATABASE_URL", f"sqlite:///{BASE_DIR / 'insiderguard.db'}"),
        secret_key=os.getenv("IG_SECRET_KEY"),
        token_minutes=int(os.getenv("IG_TOKEN_MINUTES", "30")),
        cors_origins=[o.strip() for o in os.getenv("IG_CORS_ORIGINS", "http://localhost:8501").split(",") if o.strip()],
        model_path=os.getenv("IG_MODEL_PATH", str(BASE_DIR / "models" / "active_model.joblib")),
        api_url=os.getenv("IG_API_URL", "http://127.0.0.1:8000"),
        login_max_attempts=int(os.getenv("IG_LOGIN_MAX_ATTEMPTS", "5")),
        login_window_seconds=int(os.getenv("IG_LOGIN_WINDOW_SECONDS", "900")),
        backend_mode=os.getenv("IG_BACKEND_MODE", "standalone").strip().lower(),
    )


# Operational defaults for system_configurations (policy values, not demo data).
DEFAULT_CONFIG = {
    "system_name": "InsiderGuard AI",
    "monitoring_enabled": True,
    "heartbeat_interval_seconds": 60,
    "offline_after_missed_heartbeats": 3,
    "event_retention_days": 90,
    "alert_min_risk": 0.6,
    "risk_medium_threshold": 0.4,
    "risk_high_threshold": 0.7,
    "critical_enabled": False,
    "critical_threshold": 0.9,
    "notifications_enabled": True,
    "dashboard_refresh_seconds": 30,
    "detection_window_hours": 24,
}

# key -> (type, min, max); used for validation of PATCH /system/config
CONFIG_RULES = {
    "system_name": (str, 1, 80),
    "monitoring_enabled": (bool, None, None),
    "heartbeat_interval_seconds": (int, 10, 3600),
    "offline_after_missed_heartbeats": (int, 1, 20),
    "event_retention_days": (int, 7, 3650),
    "alert_min_risk": (float, 0.0, 1.0),
    "risk_medium_threshold": (float, 0.0, 1.0),
    "risk_high_threshold": (float, 0.0, 1.0),
    "critical_enabled": (bool, None, None),
    "critical_threshold": (float, 0.0, 1.0),
    "notifications_enabled": (bool, None, None),
    "dashboard_refresh_seconds": (int, 5, 600),
    "detection_window_hours": (int, 1, 168),
}
