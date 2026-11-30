"""SQLAlchemy models. All timestamps are naive UTC. PostgreSQL compatible (JSON type, no SQLite-only features)."""
from datetime import datetime, timezone
from sqlalchemy import (Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, JSON, Table, Index, event)
from sqlalchemy.orm import relationship
from database.connection import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Role(Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True)
    name = Column(String(60), unique=True, nullable=False)
    description = Column(String(255))
    permissions = relationship("Permission", secondary=role_permissions, lazy="joined")


class Permission(Base):
    __tablename__ = "permissions"
    id = Column(Integer, primary_key=True)
    name = Column(String(60), unique=True, nullable=False)


class Administrator(Base):
    __tablename__ = "administrators"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    failed_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime)
    last_login = Column(DateTime)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    role = relationship("Role", lazy="joined")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"
    jti = Column(String(64), primary_key=True)
    expires_at = Column(DateTime, nullable=False)


class LabComputer(Base):
    __tablename__ = "lab_computers"
    id = Column(Integer, primary_key=True)
    computer_id = Column(String(60), unique=True, nullable=False, index=True)
    hostname = Column(String(120), nullable=False)
    os = Column(String(80))
    ip_address = Column(String(64))
    agent_version = Column(String(40))
    status = Column(String(20), default="active", nullable=False)  # active | disabled | revoked
    monitoring_enabled = Column(Boolean, default=True, nullable=False)
    agent_health = Column(String(20), default="unknown")  # ok | warning | error | unknown
    api_key_hash = Column(String(64), index=True)
    last_heartbeat = Column(DateTime)
    last_activity = Column(DateTime)
    registered_at = Column(DateTime, default=utcnow, nullable=False)


class LabUser(Base):
    __tablename__ = "lab_users"
    id = Column(Integer, primary_key=True)
    user_id = Column(String(60), unique=True, nullable=False, index=True)  # anonymized identifier
    department = Column(String(80))
    role = Column(String(60))
    computer_id = Column(String(60), ForeignKey("lab_computers.computer_id", ondelete="SET NULL"))
    status = Column(String(20), default="active", nullable=False)
    registered_at = Column(DateTime, default=utcnow, nullable=False)
    last_activity = Column(DateTime)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True)
    event_id = Column(String(64), unique=True, nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    user_id = Column(String(60), nullable=False)
    computer_id = Column(String(60))
    category = Column(String(40), nullable=False)
    description = Column(String(500))
    source = Column(String(60), default="agent")
    processing_status = Column(String(20), default="received")
    details = Column(JSON)  # approved metadata only
    created_at = Column(DateTime, default=utcnow, nullable=False)
    __table_args__ = (Index("ix_activity_user_ts", "user_id", "timestamp"),
                      Index("ix_activity_computer_ts", "computer_id", "timestamp"),
                      Index("ix_activity_category", "category"))


class Prediction(Base):
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True)
    prediction_id = Column(String(40), unique=True, nullable=False)
    timestamp = Column(DateTime, default=utcnow, nullable=False, index=True)
    user_id = Column(String(60), nullable=False, index=True)
    computer_id = Column(String(60))
    predicted_class = Column(String(40), nullable=False)
    risk_score = Column(Float)
    score_type = Column(String(40))
    risk_level = Column(String(10), nullable=False)
    reason = Column(Text)
    indicators = Column(JSON)
    features = Column(JSON)
    window_start = Column(DateTime)
    window_end = Column(DateTime)
    model_name = Column(String(80))
    model_version = Column(String(40))
    investigation_status = Column(String(20), default="NONE")


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    alert_id = Column(String(40), unique=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    user_id = Column(String(60), nullable=False, index=True)
    computer_id = Column(String(60))
    category = Column(String(80), nullable=False)
    severity = Column(String(10), nullable=False, index=True)
    risk_score = Column(Float)
    description = Column(Text)
    status = Column(String(20), default="NEW", nullable=False, index=True)
    assigned_to = Column(Integer, ForeignKey("administrators.id"))
    resolution_reason = Column(Text)
    prediction_id = Column(String(40))


class AlertNote(Base):
    __tablename__ = "alert_notes"
    id = Column(Integer, primary_key=True)
    alert_id = Column(String(40), ForeignKey("alerts.alert_id", ondelete="CASCADE"), nullable=False, index=True)
    administrator_id = Column(Integer, ForeignKey("administrators.id"), nullable=False)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class AlertAssignment(Base):
    __tablename__ = "alert_assignments"
    id = Column(Integer, primary_key=True)
    alert_id = Column(String(40), ForeignKey("alerts.alert_id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to = Column(Integer, ForeignKey("administrators.id"), nullable=False)
    assigned_by = Column(Integer, ForeignKey("administrators.id"), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class ModelMetric(Base):
    __tablename__ = "model_metrics"
    id = Column(Integer, primary_key=True)
    model_name = Column(String(80), nullable=False)
    version = Column(String(40), nullable=False)
    is_active = Column(Boolean, default=False)
    trained_at = Column(DateTime, default=utcnow)
    dataset_size = Column(Integer)
    accuracy = Column(Float)
    precision = Column(Float)
    recall = Column(Float)
    f1 = Column(Float)
    confusion_matrix = Column(JSON)
    classification_report = Column(JSON)
    cv_scores = Column(JSON)
    train_time_s = Column(Float)
    inference_time_ms = Column(Float)
    feature_importance = Column(JSON)
    class_distribution = Column(JSON)
    robustness = Column(JSON)
    limitations = Column(Text)


class SystemConfig(Base):
    __tablename__ = "system_configurations"
    key = Column(String(80), primary_key=True)
    value = Column(JSON)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    updated_by = Column(Integer, ForeignKey("administrators.id"))


class AuditLog(Base):
    """Append-only: ORM updates/deletes are blocked; no API exposes modification."""
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    administrator_id = Column(Integer)  # not an FK: failed logins have no admin
    actor = Column(String(255))
    action = Column(String(80), nullable=False, index=True)
    target = Column(String(120))
    timestamp = Column(DateTime, default=utcnow, nullable=False, index=True)
    result = Column(String(20), nullable=False)
    meta = Column(JSON)
    source_ip = Column(String(64))


@event.listens_for(AuditLog, "before_update")
def _audit_no_update(*_):
    raise RuntimeError("Audit log records are immutable")


@event.listens_for(AuditLog, "before_delete")
def _audit_no_delete(*_):
    raise RuntimeError("Audit log records cannot be deleted")
