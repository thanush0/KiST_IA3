"""InsiderGuard AI - Administrator API (FastAPI)."""
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, date, timezone
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Request, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session
from config import get_settings, CONFIG_RULES
from database.connection import get_db, init_db, SessionLocal
from database.models import (Administrator, RevokedToken, LabComputer, LabUser, ActivityLog, Prediction, Alert,
                             AlertNote, AlertAssignment, ModelMetric, SystemConfig, AuditLog, utcnow)
from backend import schemas as S
from backend.deps import (to_dict, audit, get_config, current_admin, admin_permissions, require, agent_computer,
                          client_ip, rate_limited, record_attempt, clear_attempts)
from backend.security import verify_password, create_token, new_api_key, hash_api_key
from backend import detection as det
from backend.reports import build_report
from utils.export import EXPORTERS

OPEN = ("NEW", "ACKNOWLEDGED", "INVESTIGATING")


@asynccontextmanager
async def lifespan(app):
    init_db()
    with SessionLocal() as db:  # retention policy
        days = get_config(db)["event_retention_days"]
        db.query(ActivityLog).filter(ActivityLog.timestamp < utcnow() - timedelta(days=days)).delete()
        db.commit()
    yield


app = FastAPI(title="InsiderGuard AI Administrator API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type", "X-Agent-Key"])


@app.exception_handler(HTTPException)
async def _http_err(_, exc):
    return JSONResponse({"error": exc.detail, "status": exc.status_code}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def _val_err(_, exc):
    errs = [f'{".".join(str(x) for x in e["loc"][1:])}: {e["msg"]}' for e in exc.errors()]
    return JSONResponse({"error": "Validation failed", "details": errs, "status": 422}, status_code=422)


@app.exception_handler(Exception)
async def _unhandled(_, exc):
    return JSONResponse({"error": "Internal server error", "status": 500}, status_code=500)


def page_of(q, page, size, ser=to_dict):
    total = q.count()
    return {"items": [ser(i) for i in q.offset((page - 1) * size).limit(size).all()], "total": total, "page": page, "page_size": size}


def computer_status(c: LabComputer, cfg: dict) -> str:
    if c.status != "active": return c.status.capitalize()
    if not c.last_heartbeat: return "Offline"
    if (utcnow() - c.last_heartbeat).total_seconds() > cfg["heartbeat_interval_seconds"] * cfg["offline_after_missed_heartbeats"]: return "Offline"
    return {"error": "Agent Error", "warning": "Warning"}.get(c.agent_health, "Online")


def comp_dict(c, cfg):
    d = to_dict(c); d["connection_status"] = computer_status(c, cfg); return d


# ------------------------------------------------------------------ public / auth
@app.get("/health")
def health(db: Session = Depends(get_db)):
    try: db.execute(text("SELECT 1")); db_ok = True
    except Exception: db_ok = False
    try: det.load_model(); model = True
    except Exception: model = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "model_loaded": model, "time": utcnow().isoformat() + "Z"}


@app.post("/auth/login")
def login(body: S.LoginRequest, request: Request, db: Session = Depends(get_db)):
    cfg, ip, email = get_settings(), client_ip(request), body.email.strip().lower()
    key = f"{ip}|{email}"
    if rate_limited(key, cfg.login_max_attempts, cfg.login_window_seconds):
        audit(db, None, "login", email, "rate_limited", ip=ip, actor=email); db.commit()
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    admin = db.query(Administrator).filter(func.lower(Administrator.email) == email).first()
    if admin and admin.locked_until and admin.locked_until > utcnow():
        audit(db, admin, "login", email, "locked", ip=ip); db.commit()
        raise HTTPException(423, "Account temporarily locked")
    if not (admin and admin.is_active and verify_password(admin.password_hash, body.password)):
        record_attempt(key)
        if admin:
            admin.failed_attempts += 1
            if admin.failed_attempts >= 10: admin.locked_until = utcnow() + timedelta(minutes=15)
        audit(db, admin, "login", email, "failed", ip=ip, actor=email); db.commit()
        raise HTTPException(401, "Invalid email or password")
    clear_attempts(key)
    admin.failed_attempts, admin.locked_until, admin.last_login = 0, None, utcnow()
    token, _, exp = create_token(admin.id)
    audit(db, admin, "login", email, "success", ip=ip); db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_at": exp.isoformat() + "Z",
            "user": {"id": admin.id, "email": admin.email, "full_name": admin.full_name, "role": admin.role.name},
            "permissions": admin_permissions(admin)}


@app.post("/auth/logout")
def logout(request: Request, admin=Depends(current_admin), db: Session = Depends(get_db)):
    db.merge(RevokedToken(jti=admin._jti, expires_at=utcnow() + timedelta(hours=1)))
    audit(db, admin, "logout", admin.email, ip=client_ip(request)); db.commit()
    return {"ok": True}


@app.get("/auth/me")
def me(admin=Depends(current_admin)):
    return {"id": admin.id, "email": admin.email, "full_name": admin.full_name, "role": admin.role.name,
            "permissions": admin_permissions(admin), "last_login": admin.last_login.isoformat() + "Z" if admin.last_login else None}


@app.get("/admins")
def admins(admin=Depends(require("view_alerts")), db: Session = Depends(get_db)):
    return [{"id": a.id, "full_name": a.full_name, "role": a.role.name} for a in db.query(Administrator).filter(Administrator.is_active.is_(True)).all()]


# ------------------------------------------------------------------ system
@app.get("/system/status")
def system_status(admin=Depends(require("view_dashboard")), db: Session = Depends(get_db)):
    cfg = get_config(db)
    try: det.load_model(); loaded = True
    except Exception: loaded = False
    comps = db.query(LabComputer).all()
    last_ev = db.query(func.max(ActivityLog.timestamp)).scalar()
    last_hb = db.query(func.max(LabComputer.last_heartbeat)).scalar()
    return {"server": "healthy", "database": "connected", "model_loaded": loaded, "model": det.active_model_info(db),
            "database_dialect": db.bind.dialect.name, "server_time": utcnow().isoformat() + "Z", "monitoring_enabled": cfg["monitoring_enabled"],
            "last_event_at": last_ev.isoformat() + "Z" if last_ev else None, "last_heartbeat_at": last_hb.isoformat() + "Z" if last_hb else None,
            "computers_online": sum(computer_status(c, cfg) in ("Online", "Warning") for c in comps)}


@app.get("/system/config")
def get_system_config(admin=Depends(require("view_config")), db: Session = Depends(get_db)):
    return {"config": get_config(db), "editable": admin.role.name == "Super Administrator" or "manage_config" in admin_permissions(admin)}


@app.patch("/system/config")
def patch_config(body: S.ConfigUpdate, request: Request, admin=Depends(require("manage_config")), db: Session = Depends(get_db)):
    cfg, new, errors = get_config(db), {}, []
    for k, v in body.values.items():
        if k not in CONFIG_RULES: errors.append(f"{k}: unknown setting"); continue
        typ, lo, hi = CONFIG_RULES[k]
        if typ is bool:
            if not isinstance(v, bool): errors.append(f"{k}: must be true/false"); continue
        elif typ is str:
            if not isinstance(v, str) or not (lo <= len(v.strip()) <= hi): errors.append(f"{k}: text of {lo}-{hi} chars"); continue
            v = v.strip()
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)): errors.append(f"{k}: must be a number"); continue
            v = typ(v)
            if not (lo <= v <= hi): errors.append(f"{k}: must be between {lo} and {hi}"); continue
        new[k] = v
    merged = {**cfg, **new}
    if merged["risk_medium_threshold"] >= merged["risk_high_threshold"]: errors.append("risk_medium_threshold must be below risk_high_threshold")
    if errors:
        audit(db, admin, "config_change", "system_config", "rejected", meta={"errors": errors}, ip=client_ip(request)); db.commit()
        raise HTTPException(422, "; ".join(errors))
    for k, v in new.items():
        if cfg.get(k) != v:
            db.merge(SystemConfig(key=k, value=v, updated_by=admin.id, updated_at=utcnow()))
            audit(db, admin, "config_change", k, meta={"old": cfg.get(k), "new": v}, ip=client_ip(request))
    db.commit()
    return {"config": get_config(db)}


# ------------------------------------------------------------------ overview
@app.get("/overview")
def overview(days: int = Query(7, ge=1, le=365), admin=Depends(require("view_dashboard")), db: Session = Depends(get_db)):
    cfg, since = get_config(db), utcnow() - timedelta(days=days)
    comps = db.query(LabComputer).all()
    cstat = Counter(computer_status(c, cfg) for c in comps)
    preds = db.query(Prediction.predicted_class, Prediction.risk_level).filter(Prediction.timestamp >= since).all()
    flagged = sum(p == det.CLASS_THREAT for p, _ in preds)
    al = db.query(Alert).filter(Alert.created_at >= since).all()
    ev_day = db.query(func.date(ActivityLog.timestamp), ActivityLog.category, func.count()).filter(ActivityLog.timestamp >= since).group_by(func.date(ActivityLog.timestamp), ActivityLog.category).all()
    al_day = db.query(func.date(Alert.created_at), Alert.severity, func.count()).filter(Alert.created_at >= since).group_by(func.date(Alert.created_at), Alert.severity).all()
    unresolved = db.query(Alert).filter(Alert.status.in_(OPEN))
    return {"days": days, "generated_at": utcnow().isoformat() + "Z",
            "kpis": {"registered_users": db.query(LabUser).count(), "total_computers": len(comps),
                     "online_computers": cstat["Online"] + cstat["Warning"], "offline_computers": cstat["Offline"] + cstat["Agent error"] + cstat["Agent Error"],
                     "total_events": db.query(ActivityLog).filter(ActivityLog.timestamp >= since).count(),
                     "normal_detections": len(preds) - flagged, "suspicious_detections": flagged,
                     "open_alerts": unresolved.count(), "high_risk_alerts": unresolved.filter(Alert.severity.in_(["HIGH", "CRITICAL"])).count()},
            "computer_status": dict(cstat),
            "alerts_by_severity": dict(Counter(a.severity for a in al)),
            "alert_categories": dict(Counter(a.category for a in al)),
            "events_by_day": [{"date": str(d), "category": c, "count": n} for d, c, n in ev_day],
            "alerts_by_day": [{"date": str(d), "severity": s, "count": n} for d, s, n in al_day],
            "risk_distribution": dict(Counter(r for _, r in preds)),
            "recent_alerts": [to_dict(a) for a in db.query(Alert).order_by(Alert.created_at.desc()).limit(8).all()],
            "recent_events": [to_dict(e, ("details",)) for e in db.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(8).all()],
            "last_event_at": (lambda t: t.isoformat() + "Z" if t else None)(db.query(func.max(ActivityLog.timestamp)).scalar())}


# ------------------------------------------------------------------ computers & agents
@app.get("/computers")
def list_computers(q: str = "", status: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
                   admin=Depends(require("view_dashboard")), db: Session = Depends(get_db)):
    cfg = get_config(db)
    qs = db.query(LabComputer)
    if q: qs = qs.filter(or_(LabComputer.computer_id.ilike(f"%{q}%"), LabComputer.hostname.ilike(f"%{q}%")))
    rows = [comp_dict(c, cfg) for c in qs.order_by(LabComputer.registered_at.desc()).all()]
    if status: rows = [r for r in rows if r["connection_status"] == status]
    return {"items": rows[(page - 1) * page_size: page * page_size], "total": len(rows), "page": page, "page_size": page_size}


@app.post("/computers", status_code=201)
def register_computer(body: S.ComputerCreate, request: Request, admin=Depends(require("manage_computers")), db: Session = Depends(get_db)):
    if db.query(LabComputer).filter_by(computer_id=body.computer_id).first(): raise HTTPException(409, "Computer ID already registered")
    key = new_api_key()
    c = LabComputer(**body.model_dump(), api_key_hash=hash_api_key(key))
    db.add(c); audit(db, admin, "computer_register", body.computer_id, ip=client_ip(request)); db.commit()
    return {**comp_dict(c, get_config(db)), "agent_api_key": key, "notice": "Store this key now; it is shown only once."}


@app.get("/computers/{computer_id}")
def get_computer(computer_id: str, admin=Depends(require("view_dashboard")), db: Session = Depends(get_db)):
    c = db.query(LabComputer).filter_by(computer_id=computer_id).first()
    if not c: raise HTTPException(404, "Computer not found")
    return comp_dict(c, get_config(db))


@app.patch("/computers/{computer_id}")
def update_computer(computer_id: str, body: S.ComputerUpdate, request: Request, admin=Depends(require("manage_computers")), db: Session = Depends(get_db)):
    c = db.query(LabComputer).filter_by(computer_id=computer_id).first()
    if not c: raise HTTPException(404, "Computer not found")
    ch = body.model_dump(exclude_unset=True)
    for k, v in ch.items(): setattr(c, k, v)
    if ch.get("status") == "revoked": c.api_key_hash = None
    audit(db, admin, "computer_update", computer_id, meta=ch, ip=client_ip(request)); db.commit()
    return comp_dict(c, get_config(db))


@app.post("/agents/heartbeat")
def heartbeat(body: S.Heartbeat, comp: LabComputer = Depends(agent_computer), db: Session = Depends(get_db)):
    comp.last_heartbeat, comp.agent_health = utcnow(), body.agent_health
    for k in ("agent_version", "ip_address", "os"):
        if getattr(body, k): setattr(comp, k, getattr(body, k))
    db.commit(); cfg = get_config(db)
    return {"ok": True, "monitoring_enabled": comp.monitoring_enabled and cfg["monitoring_enabled"], "heartbeat_interval_seconds": cfg["heartbeat_interval_seconds"]}


# ------------------------------------------------------------------ users
@app.get("/users")
def list_users(q: str = "", department: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
               admin=Depends(require("view_dashboard")), db: Session = Depends(get_db)):
    qs = db.query(LabUser)
    if q: qs = qs.filter(LabUser.user_id.ilike(f"%{q}%"))
    if department: qs = qs.filter(LabUser.department == department)
    r = page_of(qs.order_by(LabUser.registered_at.desc()), page, page_size)
    r["departments"] = sorted(d for (d,) in db.query(LabUser.department).distinct().all() if d)
    return r


@app.post("/users", status_code=201)
def create_user(body: S.UserCreate, request: Request, admin=Depends(require("manage_users")), db: Session = Depends(get_db)):
    if db.query(LabUser).filter_by(user_id=body.user_id).first(): raise HTTPException(409, "User ID already exists")
    if body.computer_id and not db.query(LabComputer).filter_by(computer_id=body.computer_id).first(): raise HTTPException(422, "Assigned computer does not exist")
    u = LabUser(**body.model_dump()); db.add(u); audit(db, admin, "user_create", body.user_id, ip=client_ip(request)); db.commit()
    return to_dict(u)


@app.get("/users/{user_id}")
def get_user(user_id: str, admin=Depends(require("view_dashboard")), db: Session = Depends(get_db)):
    u = db.query(LabUser).filter_by(user_id=user_id).first()
    if not u: raise HTTPException(404, "User not found")
    return to_dict(u)


@app.patch("/users/{user_id}")
def update_user(user_id: str, body: S.UserUpdate, request: Request, admin=Depends(require("manage_users")), db: Session = Depends(get_db)):
    u = db.query(LabUser).filter_by(user_id=user_id).first()
    if not u: raise HTTPException(404, "User not found")
    ch = body.model_dump(exclude_unset=True)
    if ch.get("computer_id") and not db.query(LabComputer).filter_by(computer_id=ch["computer_id"]).first(): raise HTTPException(422, "Assigned computer does not exist")
    for k, v in ch.items(): setattr(u, k, v)
    audit(db, admin, "user_update", user_id, meta=ch, ip=client_ip(request)); db.commit()
    return to_dict(u)


@app.get("/users/{user_id}/activity")
def user_activity(user_id: str, days: int = Query(30, ge=1, le=365), admin=Depends(require("view_activity")), db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=days)
    q = db.query(ActivityLog).filter(ActivityLog.user_id == user_id, ActivityLog.timestamp >= since)
    cats = dict(Counter(c for (c,) in q.with_entities(ActivityLog.category).all()))
    preds = db.query(Prediction).filter_by(user_id=user_id).order_by(Prediction.timestamp.desc()).limit(20).all()
    return {"user_id": user_id, "days": days, "total_events": sum(cats.values()), "by_category": cats,
            "recent_events": [to_dict(e, ("details",)) for e in q.order_by(ActivityLog.timestamp.desc()).limit(50).all()],
            "risk_history": [to_dict(p, ("features", "indicators")) for p in preds]}


@app.get("/users/{user_id}/behaviour")
def user_behaviour(user_id: str, days: int = Query(30, ge=8, le=180), admin=Depends(require("view_behaviour")), db: Session = Depends(get_db)):
    now = utcnow(); recent_start = now - timedelta(days=7); start = now - timedelta(days=days)
    ev = db.query(ActivityLog).filter(ActivityLog.user_id == user_id, ActivityLog.timestamp >= start).all()
    daily = {}
    for e in ev: daily.setdefault(e.timestamp.date(), []).append(e)
    series = [{"date": str(d), **det.window_features(v)} for d, v in sorted(daily.items())]
    recent = [e for e in ev if e.timestamp >= recent_start]; base = [e for e in ev if e.timestamp < recent_start]
    def per_day(rows, n):
        f = det.window_features(rows)
        return {k: (v / n if k != "failed_login_ratio" else v) for k, v in f.items()}
    last = db.query(Prediction).filter_by(user_id=user_id).order_by(Prediction.timestamp.desc()).first()
    return {"user_id": user_id, "days": days, "daily": series, "recent_7d_per_day": per_day(recent, 7),
            "baseline_per_day": per_day(base, max(1, days - 7)) if base else None, "baseline_available": bool(base),
            "category_distribution": dict(Counter(e.category for e in ev)),
            "latest_prediction": to_dict(last, ("features",)) if last else None,
            "indicators": det.indicators(det.window_features(recent), per_day(base, max(1, days - 7)) if base else None) if recent else []}


# ------------------------------------------------------------------ activity
@app.post("/activity", status_code=202)
def ingest_activity(body: S.ActivityBatch, comp: LabComputer = Depends(agent_computer), db: Session = Depends(get_db)):
    cfg = get_config(db)
    if not (cfg["monitoring_enabled"] and comp.monitoring_enabled):
        return {"accepted": 0, "duplicates": 0, "reason": "monitoring paused"}
    now, ids = utcnow(), [e.event_id for e in body.events if e.event_id]
    seen = {i for (i,) in db.query(ActivityLog.event_id).filter(ActivityLog.event_id.in_(ids)).all()} if ids else set()
    acc = dup = 0; latest = None
    for e in body.events:
        ts = ((e.timestamp.astimezone(timezone.utc) if e.timestamp.tzinfo else e.timestamp).replace(tzinfo=None) if e.timestamp else now)  # convert to UTC first; stripping tzinfo alone shifted offset timestamps
        if ts > now + timedelta(minutes=5): raise HTTPException(422, "Event timestamp is in the future")
        eid = e.event_id or "EVT-" + uuid.uuid4().hex[:12].upper()
        if eid in seen: dup += 1; continue
        seen.add(eid)
        db.add(ActivityLog(event_id=eid, timestamp=ts, user_id=e.user_id, computer_id=comp.computer_id, category=e.category,
                           description=e.description, details=e.details, source=comp.computer_id, processing_status="stored"))
        acc += 1; latest = max(latest or ts, ts)
        u = db.query(LabUser).filter_by(user_id=e.user_id).first()
        if u: u.last_activity = max(u.last_activity or ts, ts)
    if latest: comp.last_activity = latest
    db.commit()
    return {"accepted": acc, "duplicates": dup}


def _activity_query(db, user_id, computer_id, category, start, end, q):
    qs = db.query(ActivityLog)
    if user_id: qs = qs.filter(ActivityLog.user_id == user_id)
    if computer_id: qs = qs.filter(ActivityLog.computer_id == computer_id)
    if category: qs = qs.filter(ActivityLog.category == category)
    if start: qs = qs.filter(ActivityLog.timestamp >= datetime.combine(start, datetime.min.time()))
    if end: qs = qs.filter(ActivityLog.timestamp < datetime.combine(end, datetime.min.time()) + timedelta(days=1))
    if q: qs = qs.filter(or_(ActivityLog.event_id.ilike(f"%{q}%"), ActivityLog.description.ilike(f"%{q}%")))
    return qs.order_by(ActivityLog.timestamp.desc())


@app.get("/activity")
def list_activity(user_id: str = "", computer_id: str = "", category: str = "", start: Optional[date] = None, end: Optional[date] = None,
                  q: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=500),
                  admin=Depends(require("view_activity")), db: Session = Depends(get_db)):
    return page_of(_activity_query(db, user_id, computer_id, category, start, end, q), page, page_size, lambda e: to_dict(e, ("details",)))


@app.get("/activity/export")
def export_activity(user_id: str = "", computer_id: str = "", category: str = "", start: Optional[date] = None, end: Optional[date] = None,
                    request: Request = None, admin=Depends(require("view_activity")), db: Session = Depends(get_db)):
    rows = [to_dict(e, ("details",)) for e in _activity_query(db, user_id, computer_id, category, start, end, "").limit(10000).all()]
    rep = {"title": "Activity Export", "generated_at": utcnow().strftime("%Y-%m-%d %H:%M:%S"), "start": start or "", "end": end or "",
           "generated_by": admin.email, "summary": {"Rows": len(rows)}, "tables": {"activity": rows}}
    audit(db, admin, "report_export", "activity_csv", meta={"rows": len(rows)}, ip=client_ip(request)); db.commit()
    return Response(EXPORTERS["csv"][0](rep), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=activity.csv"})


@app.get("/activity/{event_id}")
def get_event(event_id: str, admin=Depends(require("view_activity")), db: Session = Depends(get_db)):
    e = db.query(ActivityLog).filter_by(event_id=event_id).first()
    if not e: raise HTTPException(404, "Event not found")
    return to_dict(e)


# ------------------------------------------------------------------ detection
def _store(db, admin, request, user_id, computer_id, feats, ws=None, we=None, base=None, action="run_detection"):
    cfg = get_config(db)
    try: pred, alert = det.run_and_store(db, cfg, user_id, computer_id, feats, ws, we, base)
    except det.ModelUnavailable as e: raise HTTPException(503, str(e))
    audit(db, admin, action, pred.prediction_id, meta={"user_id": user_id, "alert": alert.alert_id if alert else None}, ip=client_ip(request)); db.commit()
    return {"prediction": to_dict(pred), "alert": to_dict(alert) if alert else None}


@app.post("/predict")
def predict_endpoint(body: S.PredictRequest, request: Request, admin=Depends(require("run_detection")), db: Session = Depends(get_db)):
    bad = [k for k in body.features if k not in det.FEATURES]
    if bad: raise HTTPException(422, f"Unknown features: {bad}. Expected: {det.FEATURES}")
    if any(v < 0 for v in body.features.values()): raise HTTPException(422, "Feature values must be non-negative")
    return _store(db, admin, request, body.user_id, body.computer_id, body.features, action="predict")


@app.post("/detection/run/{user_id}")
def run_detection(user_id: str, request: Request, admin=Depends(require("run_detection")), db: Session = Depends(get_db)):
    cfg = get_config(db); end = utcnow(); start = end - timedelta(hours=cfg["detection_window_hours"])
    ev = det.events_between(db, user_id, start, end)
    if not ev: raise HTTPException(404, "No activity events for this user in the detection window")
    base = det.baseline_per_window(db, user_id, start, cfg["detection_window_hours"])
    comp = Counter(e.computer_id for e in ev).most_common(1)[0][0]
    return _store(db, admin, request, user_id, comp, det.window_features(ev), start, end, base)


@app.get("/predictions")
def list_predictions(user_id: str = "", risk_level: str = "", predicted_class: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
                     admin=Depends(require("view_detections")), db: Session = Depends(get_db)):
    qs = db.query(Prediction)
    if user_id: qs = qs.filter(Prediction.user_id == user_id)
    if risk_level: qs = qs.filter(Prediction.risk_level == risk_level)
    if predicted_class: qs = qs.filter(Prediction.predicted_class == predicted_class)
    return page_of(qs.order_by(Prediction.timestamp.desc()), page, page_size, lambda p: to_dict(p, ("features", "indicators")))


@app.get("/predictions/{prediction_id}")
def get_prediction(prediction_id: str, admin=Depends(require("view_detections")), db: Session = Depends(get_db)):
    p = db.query(Prediction).filter_by(prediction_id=prediction_id).first()
    if not p: raise HTTPException(404, "Prediction not found")
    d = to_dict(p); d["score_note"] = "Model score is an uncalibrated indicator, not a probability of malicious intent."
    d["recommendation"] = "Requires investigation by an authorised analyst; no automated action is taken against the user." if p.predicted_class == det.CLASS_THREAT else "No action indicated."
    return d


# ------------------------------------------------------------------ alerts
@app.get("/alerts")
def list_alerts(severity: str = "", status: str = "", q: str = "", user_id: str = "", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
                admin=Depends(require("view_alerts")), db: Session = Depends(get_db)):
    qs = db.query(Alert)
    if severity: qs = qs.filter(Alert.severity == severity)
    if status: qs = qs.filter(Alert.status == status)
    if user_id: qs = qs.filter(Alert.user_id == user_id)
    if q: qs = qs.filter(or_(Alert.alert_id.ilike(f"%{q}%"), Alert.user_id.ilike(f"%{q}%"), Alert.computer_id.ilike(f"%{q}%"), Alert.category.ilike(f"%{q}%")))
    return page_of(qs.order_by(Alert.created_at.desc()), page, page_size)


@app.get("/alerts/{alert_id}")
def get_alert(alert_id: str, admin=Depends(require("view_alerts")), db: Session = Depends(get_db)):
    a = db.query(Alert).filter_by(alert_id=alert_id).first()
    if not a: raise HTTPException(404, "Alert not found")
    names = {x.id: x.full_name for x in db.query(Administrator).all()}
    pred = db.query(Prediction).filter_by(prediction_id=a.prediction_id).first() if a.prediction_id else None
    ws = pred.window_start if pred and pred.window_start else a.created_at - timedelta(hours=24)
    we = pred.window_end if pred and pred.window_end else a.created_at
    related = db.query(ActivityLog).filter(ActivityLog.user_id == a.user_id, ActivityLog.timestamp >= ws, ActivityLog.timestamp <= we).order_by(ActivityLog.timestamp.desc()).limit(100).all()
    d = to_dict(a); d["assigned_name"] = names.get(a.assigned_to)
    return {"alert": d, "prediction": to_dict(pred) if pred else None,
            "notes": [{**to_dict(n), "author": names.get(n.administrator_id)} for n in db.query(AlertNote).filter_by(alert_id=alert_id).order_by(AlertNote.created_at).all()],
            "assignments": [{**to_dict(x), "assignee": names.get(x.assigned_to), "by": names.get(x.assigned_by)} for x in db.query(AlertAssignment).filter_by(alert_id=alert_id).all()],
            "history": [to_dict(h) for h in db.query(AuditLog).filter(AuditLog.target == alert_id).order_by(AuditLog.timestamp).all()],
            "related_events": [to_dict(e, ("details",)) for e in related]}


@app.patch("/alerts/{alert_id}")
def update_alert(alert_id: str, body: S.AlertUpdate, request: Request, admin=Depends(require("manage_alerts")), db: Session = Depends(get_db)):
    a = db.query(Alert).filter_by(alert_id=alert_id).first()
    if not a: raise HTTPException(404, "Alert not found")
    ip, meta = client_ip(request), {}
    if body.assigned_to is not None:
        target = db.get(Administrator, body.assigned_to)
        if not target or not target.is_active: raise HTTPException(422, "Assignee not found")
        meta["assigned_to"] = {"old": a.assigned_to, "new": body.assigned_to}
        a.assigned_to = body.assigned_to
        db.add(AlertAssignment(alert_id=alert_id, assigned_to=body.assigned_to, assigned_by=admin.id))
        audit(db, admin, "alert_assign", alert_id, meta=meta["assigned_to"], ip=ip)
    if body.status and body.status != a.status:
        if body.status in ("RESOLVED", "FALSE_POSITIVE") and not (body.resolution_reason or a.resolution_reason):
            raise HTTPException(422, "A resolution reason is required to close an alert")
        audit(db, admin, "alert_status_change", alert_id, meta={"old": a.status, "new": body.status}, ip=ip)
        a.status = body.status
        p = db.query(Prediction).filter_by(prediction_id=a.prediction_id).first() if a.prediction_id else None
        if p: p.investigation_status = body.status
    if body.resolution_reason is not None: a.resolution_reason = body.resolution_reason
    a.updated_at = utcnow(); db.commit()
    return to_dict(a)


@app.post("/alerts/{alert_id}/notes", status_code=201)
def add_note(alert_id: str, body: S.NoteCreate, request: Request, admin=Depends(require("manage_alerts")), db: Session = Depends(get_db)):
    if not db.query(Alert).filter_by(alert_id=alert_id).first(): raise HTTPException(404, "Alert not found")
    n = AlertNote(alert_id=alert_id, administrator_id=admin.id, note=body.note.strip())
    db.add(n); audit(db, admin, "alert_note", alert_id, ip=client_ip(request)); db.commit()
    return to_dict(n)


# ------------------------------------------------------------------ models
@app.get("/models")
def models(admin=Depends(require("view_models")), db: Session = Depends(get_db)):
    try: det.load_model(); loaded = True
    except Exception: loaded = False
    names = sorted({m for (m,) in db.query(ModelMetric.model_name).distinct().all()})
    return {"active": det.active_model_info(db), "model_file_loaded": loaded, "evaluated_models": names, "features": det.FEATURES}


@app.get("/metrics")
def metrics(admin=Depends(require("view_models")), db: Session = Depends(get_db)):
    latest = db.query(func.max(ModelMetric.trained_at)).scalar()
    rows = db.query(ModelMetric).order_by(ModelMetric.trained_at.desc(), ModelMetric.id).all()
    return {"items": [to_dict(m) for m in rows], "total": len(rows)}


# ------------------------------------------------------------------ reports & audit
@app.get("/reports")
def report_types(admin=Depends(require("generate_reports"))):
    from backend.reports import TITLES
    return {"types": [{"id": k, "title": v} for k, v in TITLES.items()], "formats": list(EXPORTERS)}


@app.post("/reports/generate")
def generate_report(body: S.ReportRequest, request: Request, admin=Depends(require("generate_reports")), db: Session = Depends(get_db)):
    if body.end < body.start: raise HTTPException(422, "End date must not be before start date")
    if (body.end - body.start).days > 366: raise HTTPException(422, "Date range limited to 366 days")
    rep = build_report(db, body.report_type, body.start, body.end, admin, body.user_id, body.computer_id)
    fn, mime = EXPORTERS[body.format]
    data = fn(rep)
    audit(db, admin, "report_export", body.report_type, meta={"format": body.format, "start": str(body.start), "end": str(body.end)}, ip=client_ip(request)); db.commit()
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{body.report_type}.{body.format}"'})


@app.get("/audit-logs")
def audit_logs(action: str = "", result: str = "", actor: str = "", start: Optional[date] = None, end: Optional[date] = None,
               page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
               admin=Depends(require("view_audit")), db: Session = Depends(get_db)):
    qs = db.query(AuditLog)
    if action: qs = qs.filter(AuditLog.action == action)
    if result: qs = qs.filter(AuditLog.result == result)
    if actor: qs = qs.filter(AuditLog.actor.ilike(f"%{actor}%"))
    if start: qs = qs.filter(AuditLog.timestamp >= datetime.combine(start, datetime.min.time()))
    if end: qs = qs.filter(AuditLog.timestamp < datetime.combine(end, datetime.min.time()) + timedelta(days=1))
    r = page_of(qs.order_by(AuditLog.id.desc()), page, page_size)
    r["actions"] = sorted(a for (a,) in db.query(AuditLog.action).distinct().all())
    return r
