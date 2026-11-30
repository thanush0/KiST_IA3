"""Bridges the trained scikit-learn model with activity data. No model => honest 'unavailable' (no fake scores)."""
import math, os, uuid
from collections import Counter
from datetime import datetime, timedelta
import joblib
import pandas as pd
from sqlalchemy.orm import Session
from config import get_settings
from database.models import ActivityLog, Prediction, Alert, ModelMetric, utcnow

FEATURES = ["login_count", "failed_login_ratio", "after_hours_events", "file_access_count",
            "sensitive_access_count", "usb_events", "upload_mb", "external_connections"]
FEATURE_LABELS = {
    "login_count": "Login frequency", "failed_login_ratio": "Failed login ratio",
    "after_hours_events": "After-hours activity", "file_access_count": "File access frequency",
    "sensitive_access_count": "Sensitive resource access", "usb_events": "USB usage",
    "upload_mb": "Network upload volume (MB)", "external_connections": "External connections",
}
FEATURE_TO_ALERT = {
    "failed_login_ratio": "Repeated login failures", "sensitive_access_count": "Unusual sensitive file access",
    "file_access_count": "Unusual download activity", "usb_events": "Unexpected USB activity",
    "upload_mb": "Unusual network transfer", "after_hours_events": "After-hours activity",
    "external_connections": "Unusual external connections",
}
CLASS_NORMAL, CLASS_THREAT = "Normal Activity", "Potential Insider Threat"
_cache = {"path": None, "mtime": None, "model": None}


class ModelUnavailable(Exception):
    pass


def load_model():
    path = get_settings().model_path
    if not os.path.exists(path):
        raise ModelUnavailable("No trained model found. Train one with scripts/train_models.py or set IG_MODEL_PATH.")
    m = os.path.getmtime(path)
    if _cache["path"] != path or _cache["mtime"] != m:
        _cache.update(path=path, mtime=m, model=joblib.load(path))
    return _cache["model"]


def window_features(events) -> dict:
    c = Counter(e.category for e in events)
    logins = c["login_success"] + c["login_failure"]
    upload = 0.0
    for e in events:
        if e.category == "data_transfer":
            try: upload += float((e.details or {}).get("bytes_mb", 0) or 0)
            except (TypeError, ValueError): pass
    return {"login_count": float(logins), "failed_login_ratio": (c["login_failure"] / logins) if logins else 0.0,
            "after_hours_events": float(c["after_hours"]), "file_access_count": float(c["file_access"]),
            "sensitive_access_count": float(c["sensitive_access"]), "usb_events": float(c["usb_connection"]),
            "upload_mb": upload, "external_connections": float(c["external_connection"])}


def events_between(db: Session, user_id: str, start: datetime, end: datetime):
    return db.query(ActivityLog).filter(ActivityLog.user_id == user_id, ActivityLog.timestamp >= start,
                                        ActivityLog.timestamp < end).all()


def baseline_per_window(db: Session, user_id: str, before: datetime, window_hours: int, days: int = 14) -> dict | None:
    """Average feature values per window over the `days` preceding the current window."""
    start = before - timedelta(days=days)
    ev = events_between(db, user_id, start, before)
    if not ev:
        return None
    f = window_features(ev)
    n = max(1.0, days * 24 / window_hours)
    for k in FEATURES:
        if k != "failed_login_ratio":
            f[k] = f[k] / n
    return f


def indicators(features: dict, baseline: dict | None) -> list[dict]:
    """Descriptive behavioural indicators (recent vs the user's own baseline). Not a model explanation."""
    out = []
    for k in FEATURES:
        v = features.get(k, 0.0)
        if v <= 0: continue
        if baseline is None:
            continue
        b = baseline.get(k, 0.0)
        if (b > 0 and v >= 2 * b) or (b == 0 and k in ("usb_events", "sensitive_access_count", "external_connections", "after_hours_events") and v > 0):
            out.append({"feature": k, "label": FEATURE_LABELS[k], "recent": round(v, 3), "baseline": round(b, 3),
                        "note": "above personal baseline" if b > 0 else "no activity of this type in baseline period"})
    return out


def predict(features: dict) -> dict:
    model = load_model()
    X = pd.DataFrame([[features.get(f, 0.0) for f in FEATURES]], columns=FEATURES)
    cls = int(model.predict(X)[0])
    score, stype = None, "class_only"
    if hasattr(model, "predict_proba"):
        try:
            idx = list(model.classes_).index(1)
            score, stype = float(model.predict_proba(X)[0][idx]), "uncalibrated_model_score"
        except Exception: pass
    if score is None and hasattr(model, "decision_function"):
        d = float(model.decision_function(X).ravel()[0])
        score, stype = 1 / (1 + math.exp(-d)), "uncalibrated_model_score"
    return {"cls": cls, "score": score, "score_type": stype}


def risk_level(cls: int, score, cfg: dict) -> str:
    if score is None:
        return "HIGH" if cls == 1 else "LOW"
    if cls == 0 and score < cfg["risk_medium_threshold"]: return "LOW"
    if score >= cfg["risk_high_threshold"]: return "HIGH"
    if score >= cfg["risk_medium_threshold"]: return "MEDIUM"
    return "LOW"


def severity_for(score, cfg: dict) -> str:
    s = score if score is not None else 1.0
    if cfg.get("critical_enabled") and s >= cfg["critical_threshold"]: return "CRITICAL"
    if s >= cfg["risk_high_threshold"]: return "HIGH"
    if s >= cfg["risk_medium_threshold"]: return "MEDIUM"
    return "LOW"


def active_model_info(db: Session) -> dict:
    row = db.query(ModelMetric).filter(ModelMetric.is_active.is_(True)).order_by(ModelMetric.id.desc()).first()
    return {"name": row.model_name, "version": row.version} if row else {"name": "unregistered", "version": "n/a"}


def run_and_store(db: Session, cfg: dict, user_id: str, computer_id, features: dict, w_start=None, w_end=None,
                  baseline=None) -> tuple[Prediction, Alert | None]:
    res = predict(features)
    info = active_model_info(db)
    lvl = risk_level(res["cls"], res["score"], cfg)
    inds = indicators(features, baseline)
    pred = Prediction(prediction_id="PRD-" + uuid.uuid4().hex[:10].upper(), user_id=user_id, computer_id=computer_id,
                      predicted_class=CLASS_THREAT if res["cls"] == 1 else CLASS_NORMAL, risk_score=res["score"],
                      score_type=res["score_type"], risk_level=lvl, features=features, indicators=inds,
                      window_start=w_start, window_end=w_end, model_name=info["name"], model_version=info["version"],
                      reason=("Model flagged this activity window for review; " + (", ".join(i["label"] for i in inds) or "no single indicator exceeded baseline"))
                      if res["cls"] == 1 else "No anomalous pattern flagged by the model", investigation_status="NONE")
    db.add(pred)
    alert = None
    if res["cls"] == 1 and (res["score"] is None or res["score"] >= cfg["alert_min_risk"]):
        dup = db.query(Alert).filter(Alert.user_id == user_id, Alert.status.in_(["NEW", "ACKNOWLEDGED", "INVESTIGATING"])).first()
        if not dup:
            cat = FEATURE_TO_ALERT[inds[0]["feature"]] if len(inds) == 1 else "Combined behavioural anomalies"
            alert = Alert(alert_id="ALT-" + uuid.uuid4().hex[:10].upper(), user_id=user_id, computer_id=computer_id,
                          category=cat, severity=severity_for(res["score"], cfg), risk_score=res["score"],
                          prediction_id=pred.prediction_id, status="NEW",
                          description="Potential Insider Threat indicator - requires investigation. A model score is an indicator, not proof of intent.")
            db.add(alert)
            pred.investigation_status = "NEW"
    db.flush()
    return pred, alert
