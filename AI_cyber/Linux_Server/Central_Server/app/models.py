from datetime import datetime, timezone
from sqlalchemy import String, DateTime, Boolean, Integer, Float, ForeignKey, Text, JSON, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator
from .db import Base
def now(): return datetime.now(timezone.utc)
class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on every backend.
    SQLite (and some drivers) drop tzinfo, which made comparisons such as `last_seen >= now` raise
    `TypeError: can't compare offset-naive and offset-aware datetimes` (GET /api/v1/agents returned 500).
    Values are stored as UTC and always returned as aware UTC datetimes."""
    impl = DateTime(timezone=True)
    cache_ok = True
    def process_bind_param(self, value, dialect):
        if value is None: return None
        if value.tzinfo is None: value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    def process_result_value(self, value, dialect):
        if value is None: return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
class Agent(Base):
    __tablename__="agents"
    id: Mapped[str]=mapped_column(String(64), primary_key=True)
    computer_name: Mapped[str]=mapped_column(String(255))
    operating_system: Mapped[str]=mapped_column(String(100))
    agent_version: Mapped[str]=mapped_column(String(50))
    token_hash: Mapped[str]=mapped_column(String(64))
    status: Mapped[str]=mapped_column(String(24), default="ACTIVE")
    registered_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
    last_seen: Mapped[datetime|None]=mapped_column(UTCDateTime(), nullable=True)
    revoked_at: Mapped[datetime|None]=mapped_column(UTCDateTime(), nullable=True)
    token_issued_at: Mapped[datetime|None]=mapped_column(UTCDateTime(), nullable=True)
class Admin(Base):
    __tablename__="administrators"
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    username: Mapped[str]=mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str]=mapped_column(String(256))
    role: Mapped[str]=mapped_column(String(30), default="ADMIN")
    active: Mapped[bool]=mapped_column(Boolean, default=True)
    created_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
class Activity(Base):
    __tablename__="activity_logs"
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    event_id: Mapped[str]=mapped_column(String(128), unique=True, index=True)
    agent_id: Mapped[str]=mapped_column(ForeignKey("agents.id"), index=True)
    computer_id: Mapped[str]=mapped_column(String(128), index=True)
    user_id: Mapped[str|None]=mapped_column(String(128), nullable=True, index=True)
    event_type: Mapped[str]=mapped_column(String(64), index=True)
    event_timestamp: Mapped[datetime]=mapped_column(UTCDateTime(), index=True)
    ingested_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
    metadata_json: Mapped[dict]=mapped_column(JSON, default=dict)
    processing_status: Mapped[str]=mapped_column(String(24), default="PROCESSED")
class Prediction(Base):
    __tablename__="predictions"
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    prediction_id: Mapped[str]=mapped_column(String(64), unique=True, index=True)
    event_id: Mapped[str]=mapped_column(String(128), index=True)
    user_id: Mapped[str|None]=mapped_column(String(128), nullable=True, index=True)
    computer_id: Mapped[str]=mapped_column(String(128), index=True)
    predicted_class: Mapped[str]=mapped_column(String(40))
    risk_level: Mapped[str]=mapped_column(String(16))
    risk_score: Mapped[int]=mapped_column(Integer)
    model_name: Mapped[str]=mapped_column(String(100), default="Rules baseline")
    model_version: Mapped[str]=mapped_column(String(50), default="1.0")
    inference_ms: Mapped[float]=mapped_column(Float, default=0)
    created_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
    risk_reasons: Mapped[list]=mapped_column(JSON, default=list)
class Alert(Base):
    __tablename__="alerts"
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    alert_id: Mapped[str]=mapped_column(String(64), unique=True, index=True)
    event_id: Mapped[str]=mapped_column(String(128), index=True)
    prediction_id: Mapped[str]=mapped_column(String(64))
    user_id: Mapped[str|None]=mapped_column(String(128), nullable=True, index=True)
    computer_id: Mapped[str]=mapped_column(String(128), index=True)
    event_type: Mapped[str]=mapped_column(String(64))
    risk_score: Mapped[int]=mapped_column(Integer)
    severity: Mapped[str]=mapped_column(String(16), index=True)
    reason: Mapped[str]=mapped_column(Text)
    status: Mapped[str]=mapped_column(String(24), default="NEW", index=True)
    assigned_analyst: Mapped[str|None]=mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
    updated_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now, onupdate=now)
class AlertNote(Base):
    __tablename__="alert_notes"
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    alert_id: Mapped[str]=mapped_column(ForeignKey("alerts.alert_id"), index=True)
    author: Mapped[str]=mapped_column(String(80))
    note: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
class AuditLog(Base):
    __tablename__="audit_logs"
    id: Mapped[int]=mapped_column(Integer, primary_key=True)
    actor: Mapped[str]=mapped_column(String(100))
    action: Mapped[str]=mapped_column(String(100))
    resource: Mapped[str]=mapped_column(String(100))
    created_at: Mapped[datetime]=mapped_column(UTCDateTime(), default=now)
    details: Mapped[dict]=mapped_column(JSON, default=dict)
Index("ix_activity_user_time", Activity.user_id, Activity.event_timestamp)
