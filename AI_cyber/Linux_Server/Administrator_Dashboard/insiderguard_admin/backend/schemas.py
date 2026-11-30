import re
from datetime import date, datetime
from typing import Optional, Literal, List, Dict, Any
from pydantic import BaseModel, Field, field_validator

IDPAT = r"^[A-Za-z0-9_.\-]{2,60}$"
CATEGORIES = ["login_success", "login_failure", "file_access", "sensitive_access", "usb_connection",
              "data_transfer", "network_activity", "after_hours", "external_connection", "system_event"]
# Data minimisation: reject payloads that look like prohibited content.
FORBIDDEN_KEYS = {"password", "passwd", "keystrokes", "keylog", "file_content", "contents", "message_body",
                  "email_body", "chat", "clipboard", "screenshot"}


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class ComputerCreate(BaseModel):
    computer_id: str = Field(pattern=IDPAT)
    hostname: str = Field(min_length=1, max_length=120)
    os: Optional[str] = Field(default=None, max_length=80)
    ip_address: Optional[str] = Field(default=None, max_length=64)
    agent_version: Optional[str] = Field(default=None, max_length=40)


class ComputerUpdate(BaseModel):
    hostname: Optional[str] = Field(default=None, min_length=1, max_length=120)
    os: Optional[str] = Field(default=None, max_length=80)
    ip_address: Optional[str] = Field(default=None, max_length=64)
    monitoring_enabled: Optional[bool] = None
    status: Optional[Literal["active", "disabled", "revoked"]] = None


class Heartbeat(BaseModel):
    agent_version: Optional[str] = Field(default=None, max_length=40)
    agent_health: Literal["ok", "warning", "error"] = "ok"
    ip_address: Optional[str] = Field(default=None, max_length=64)
    os: Optional[str] = Field(default=None, max_length=80)


class UserCreate(BaseModel):
    user_id: str = Field(pattern=IDPAT)
    department: Optional[str] = Field(default=None, max_length=80)
    role: Optional[str] = Field(default=None, max_length=60)
    computer_id: Optional[str] = Field(default=None, pattern=IDPAT)
    status: Literal["active", "disabled"] = "active"


class UserUpdate(BaseModel):
    department: Optional[str] = Field(default=None, max_length=80)
    role: Optional[str] = Field(default=None, max_length=60)
    computer_id: Optional[str] = Field(default=None, pattern=IDPAT)
    status: Optional[Literal["active", "disabled"]] = None


class ActivityEvent(BaseModel):
    event_id: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_.\-:]{4,64}$")
    timestamp: Optional[datetime] = None
    user_id: str = Field(pattern=IDPAT)
    category: Literal[tuple(CATEGORIES)]
    description: Optional[str] = Field(default=None, max_length=500)
    details: Optional[Dict[str, Any]] = None

    @field_validator("details")
    @classmethod
    def _no_sensitive(cls, v):
        if v is None: return v
        if len(str(v)) > 4000: raise ValueError("details too large")
        bad = FORBIDDEN_KEYS & {str(k).lower() for k in v}
        if bad: raise ValueError(f"prohibited fields (not collected by policy): {sorted(bad)}")
        return v


class ActivityBatch(BaseModel):
    events: List[ActivityEvent] = Field(min_length=1, max_length=500)


class PredictRequest(BaseModel):
    user_id: str = Field(pattern=IDPAT)
    computer_id: Optional[str] = Field(default=None, pattern=IDPAT)
    features: Dict[str, float]


class AlertUpdate(BaseModel):
    status: Optional[Literal["NEW", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "FALSE_POSITIVE"]] = None
    assigned_to: Optional[int] = None
    resolution_reason: Optional[str] = Field(default=None, max_length=2000)


class NoteCreate(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class ReportRequest(BaseModel):
    report_type: Literal["daily_security", "weekly_security", "monthly_security", "suspicious_activity",
                         "computer_activity", "user_activity", "alert_investigation", "model_performance"]
    format: Literal["csv", "json", "pdf"] = "pdf"
    start: date
    end: date
    user_id: Optional[str] = Field(default=None, pattern=IDPAT)
    computer_id: Optional[str] = Field(default=None, pattern=IDPAT)


class ConfigUpdate(BaseModel):
    values: Dict[str, Any] = Field(min_length=1)
