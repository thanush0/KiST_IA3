from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
class Settings(BaseSettings):
    app_name: str = "InsiderGuard AI Central Server"
    database_url: str = "sqlite:///./data/insiderguard.db"
    secret_key: str = "CHANGE-ME-TO-A-LONG-RANDOM-SECRET"
    admin_bootstrap_username: str = "admin"
    admin_bootstrap_password: str = "CHANGE-ME-NOW"
    cors_origins: str = "http://127.0.0.1:8501"
    max_batch_size: int = 100
    agent_token_ttl_days: int = 365
    agent_enrollment_secret: str = ""
    heartbeat_offline_seconds: int = 180
    alert_min_score: int = 35  # rule score at/above which an alert (MEDIUM) is opened. The strongest per-interval indicator the real agent can emit (>=5 failed logins) scores 35.
    clock_skew_tolerance_seconds: int = 300  # accepted agent clock lead; events further in the future are rejected
    aggregation_timezone: str = "Asia/Kolkata"
    model_sha256: str = ""  # optional pin: refuse to deserialize a model artifact whose SHA-256 differs
    model_path: str = ""
    model_metadata_path: str = ""
    active_model_name: str = ""
    log_level: str = "INFO"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    @property
    def cors_origin_list(self): return [x.strip() for x in self.cors_origins.split(",") if x.strip()]
settings = Settings()
