import time
from collections import defaultdict
from datetime import datetime
from fastapi import Depends, HTTPException, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import jwt
from database.connection import get_db
from database.models import Administrator, AuditLog, RevokedToken, LabComputer, SystemConfig, utcnow
from backend.security import decode_token, hash_api_key
from config import DEFAULT_CONFIG

_bearer = HTTPBearer(auto_error=False)
SENSITIVE_COLUMNS = {"password_hash", "api_key_hash"}


def to_dict(obj, exclude=()):
    out = {}
    for c in obj.__table__.columns:
        if c.name in SENSITIVE_COLUMNS or c.name in exclude: continue
        v = getattr(obj, c.name)
        out[c.name] = v.isoformat() + "Z" if isinstance(v, datetime) else v
    return out


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def audit(db: Session, admin, action: str, target: str = None, result: str = "success", meta=None, ip=None, actor=None):
    """Adds an audit record to the session (caller commits)."""
    db.add(AuditLog(administrator_id=getattr(admin, "id", None), actor=actor or getattr(admin, "email", None),
                    action=action, target=target, result=result, meta=meta, source_ip=ip))


def get_config(db: Session) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    for row in db.query(SystemConfig).all():
        cfg[row.key] = row.value
    return cfg


def current_admin(creds: HTTPAuthorizationCredentials = Depends(_bearer), db: Session = Depends(get_db)):
    if not creds:
        raise HTTPException(401, "Authentication required")
    try:
        payload = decode_token(creds.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")
    if db.get(RevokedToken, payload["jti"]):
        raise HTTPException(401, "Session ended")
    admin = db.get(Administrator, int(payload["sub"]))
    if not admin or not admin.is_active:
        raise HTTPException(401, "Account unavailable")
    admin._jti = payload["jti"]
    admin._exp = payload["exp"]
    return admin


def admin_permissions(admin) -> list[str]:
    return sorted(p.name for p in admin.role.permissions)


def require(permission: str):
    def dep(admin: Administrator = Depends(current_admin)):
        if permission not in admin_permissions(admin):
            raise HTTPException(403, f"Permission '{permission}' required")
        return admin
    return dep


def agent_computer(x_agent_key: str = Header(default=None), db: Session = Depends(get_db)) -> LabComputer:
    if not x_agent_key:
        raise HTTPException(401, "Agent key required")
    comp = db.query(LabComputer).filter(LabComputer.api_key_hash == hash_api_key(x_agent_key)).first()
    if not comp:
        raise HTTPException(401, "Invalid agent key")
    if comp.status != "active":
        raise HTTPException(403, "Agent is disabled or revoked")
    return comp


# --- login rate limiting (in-memory; use a shared store such as Redis if running multiple workers) ---
_attempts: dict[str, list[float]] = defaultdict(list)


def rate_limited(key: str, max_attempts: int, window: int) -> bool:
    now = time.time()
    _attempts[key] = [t for t in _attempts[key] if now - t < window]
    return len(_attempts[key]) >= max_attempts


def record_attempt(key: str):
    _attempts[key].append(time.time())


def clear_attempts(key: str):
    _attempts.pop(key, None)
