from collections import Counter
from datetime import datetime, timedelta, date
from sqlalchemy.orm import Session
from database.models import Alert, ActivityLog, Prediction, LabComputer, ModelMetric, AlertNote, Administrator, utcnow
from backend.deps import to_dict
from backend.detection import CLASS_THREAT

TITLES = {"daily_security": "Daily Security Report", "weekly_security": "Weekly Security Report",
          "monthly_security": "Monthly Security Report", "suspicious_activity": "Suspicious Activity Report",
          "computer_activity": "Computer Monitoring Report", "user_activity": "User Activity Report",
          "alert_investigation": "Alert Investigation Report", "model_performance": "ML Model Performance Report"}


def _d(rows, cols=None):
    out = []
    for r in rows:
        d = to_dict(r)
        out.append({k: d[k] for k in cols if k in d} if cols else d)
    return out


def build_report(db: Session, rtype: str, start: date, end: date, admin, user_id=None, computer_id=None) -> dict:
    s, e = datetime.combine(start, datetime.min.time()), datetime.combine(end, datetime.min.time()) + timedelta(days=1)
    ev_q = db.query(ActivityLog).filter(ActivityLog.timestamp >= s, ActivityLog.timestamp < e)
    pr_q = db.query(Prediction).filter(Prediction.timestamp >= s, Prediction.timestamp < e)
    al_q = db.query(Alert).filter(Alert.created_at >= s, Alert.created_at < e)
    for q, col_u, col_c in ((ev_q, ActivityLog.user_id, ActivityLog.computer_id), (pr_q, Prediction.user_id, Prediction.computer_id),
                            (al_q, Alert.user_id, Alert.computer_id)):
        pass
    if user_id:
        ev_q, pr_q, al_q = ev_q.filter(ActivityLog.user_id == user_id), pr_q.filter(Prediction.user_id == user_id), al_q.filter(Alert.user_id == user_id)
    if computer_id:
        ev_q, pr_q, al_q = ev_q.filter(ActivityLog.computer_id == computer_id), pr_q.filter(Prediction.computer_id == computer_id), al_q.filter(Alert.computer_id == computer_id)
    alerts, preds = al_q.order_by(Alert.created_at.desc()).all(), pr_q.order_by(Prediction.timestamp.desc()).all()
    n_events = ev_q.count()
    flagged = [p for p in preds if p.predicted_class == CLASS_THREAT]
    summary = {"Total activity events": n_events, "Detections (predictions)": len(preds),
               "Flagged as Potential Insider Threat (requires investigation)": len(flagged), "Alerts raised": len(alerts),
               "Unresolved alerts": sum(a.status in ("NEW", "ACKNOWLEDGED", "INVESTIGATING") for a in alerts)}
    summary.update({f"Alerts - {k}": v for k, v in Counter(a.severity for a in alerts).items()})
    summary.update({f"Status - {k}": v for k, v in Counter(a.status for a in alerts).items()})
    names = {a.id: a.full_name for a in db.query(Administrator).all()}
    acols = ["alert_id", "created_at", "user_id", "computer_id", "category", "severity", "risk_score", "status", "assigned_to", "resolution_reason"]
    tables = {}
    if rtype in ("daily_security", "weekly_security", "monthly_security"):
        tables["alerts"] = _d(alerts, acols)
        tables["flagged_detections"] = _d(flagged, ["prediction_id", "timestamp", "user_id", "computer_id", "risk_score", "risk_level", "reason"])
    elif rtype == "suspicious_activity":
        tables["flagged_detections"] = _d(flagged, ["prediction_id", "timestamp", "user_id", "computer_id", "risk_score", "risk_level", "reason", "indicators"])
        tables["alerts"] = _d(alerts, acols)
    elif rtype == "computer_activity":
        by = Counter(c for (c,) in ev_q.with_entities(ActivityLog.computer_id).all())
        tables["events_per_computer"] = [{"computer_id": k or "(unknown)", "events": v} for k, v in by.most_common()]
        tables["registered_computers"] = _d(db.query(LabComputer).all(), ["computer_id", "hostname", "os", "agent_version", "status", "last_heartbeat", "last_activity"])
    elif rtype == "user_activity":
        cnt = Counter((u, c) for u, c in ev_q.with_entities(ActivityLog.user_id, ActivityLog.category).all())
        tables["events_per_user_category"] = [{"user_id": u, "category": c, "events": n} for (u, c), n in sorted(cnt.items())]
        tables["detections"] = _d(preds, ["prediction_id", "timestamp", "user_id", "predicted_class", "risk_score", "risk_level"])
    elif rtype == "alert_investigation":
        rows = _d(alerts, acols)
        for r in rows:
            r["assigned_to"] = names.get(r["assigned_to"], "")
            r["notes"] = db.query(AlertNote).filter(AlertNote.alert_id == r["alert_id"]).count()
        tables["alerts"] = rows
    elif rtype == "model_performance":
        ms = db.query(ModelMetric).order_by(ModelMetric.id.desc()).all()
        tables["model_metrics"] = _d(ms, ["model_name", "version", "is_active", "trained_at", "dataset_size", "accuracy", "precision", "recall", "f1", "train_time_s", "inference_time_ms"])
        summary = {"Models evaluated": len(ms), "Note": "Metrics are read from stored evaluation results; none are fabricated."}
    return {"title": TITLES[rtype], "generated_at": utcnow().strftime("%Y-%m-%d %H:%M:%S"), "start": str(start), "end": str(end),
            "generated_by": f"{admin.full_name} ({admin.role.name})", "summary": summary, "tables": tables}
