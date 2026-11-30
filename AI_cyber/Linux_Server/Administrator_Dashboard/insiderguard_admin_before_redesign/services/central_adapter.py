"""Central Server backend mode.

The Central Server (insiderguard_central_server) is the single source of truth for agents, activity, predictions,
alerts, investigation notes and the audit log. In `IG_BACKEND_MODE=central` the dashboard pages are unchanged: this module
translates their page-level calls (e.g. GET /overview) into Central Server `/api/v1/...` calls and reshapes the JSON.

Nothing is invented here. Where the Central Server has no equivalent (behaviour baselines, user/computer management,
editable configuration, model evaluation metrics, server-side RBAC) the call fails with an explicit 501 "not available".
Permissions below only control which UI controls are shown; the Central Server itself has one ADMIN role and enforces
authentication, not fine-grained authorisation.
"""
import csv, io
from datetime import datetime, timedelta, timezone
import requests
from utils import export

# What the Central Server can actually do for an ADMIN. Absent: manage_users/computers/config, run_detection, view_behaviour, view_config.
CENTRAL_PERMISSIONS = ["view_dashboard", "view_activity", "view_detections", "view_alerts", "manage_alerts", "view_models", "generate_reports", "view_audit"]
EVENT_TYPES = ["LOGIN_SUCCESS", "LOGIN_FAILURE", "LOGIN_ACTIVITY", "FILE_ACCESS", "FILE_ACTIVITY", "SENSITIVE_RESOURCE_ACCESS", "USB_CONNECTED", "USB_TRANSFER",
               "USB_ACTIVITY", "NETWORK_ACTIVITY", "DATA_TRANSFER", "AFTER_HOURS_ACTIVITY", "EXTERNAL_CONNECTION", "SYSTEM_ACTIVITY", "SYSTEM_HEALTH"]
REPORT_TYPES = [{"id": "security_summary", "title": "Security summary (computers, detections, alerts)"},
                {"id": "alerts", "title": "Security alerts"}, {"id": "computers", "title": "Laboratory computers"}]
FORMATS = ["csv", "json", "pdf"]


class Resp:
    """Minimal stand-in for requests.Response used by services.api_client."""
    def __init__(self, status, data=None, content=None, ctype="application/json"):
        self.status_code, self._data, self.headers = status, data, {"content-type": ctype}
        self.content = content if content is not None else b""
        self.text = (self.content.decode("utf-8", "replace") if content is not None else str(data))
    def json(self): return self._data


def _err(status, msg): return Resp(status, {"error": msg})
def _na(what): return _err(501, f"{what} is not available when the dashboard is connected to the Central Server.")


def _iso(v): return v if v is None or isinstance(v, str) else v.isoformat()
def _dt(s):
    try: return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError: return None
def _lim(p): ps = int(p.get("page_size", 25)); return ps, (max(1, int(p.get("page", 1))) - 1) * ps


class Central:
    def __init__(self, base_url, token=None, session=None, timeout=20):
        self.base, self.token, self.s, self.timeout = base_url.rstrip("/"), token, session or requests, timeout

    # -- transport -------------------------------------------------------------------------------------------------
    def _call(self, method, path, params=None, json=None):
        h = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        return self.s.request(method, self.base + path, headers=h, params={k: v for k, v in (params or {}).items() if v not in (None, "")}, json=json, timeout=self.timeout)
    def _ok(self, method, path, params=None, json=None):
        r = self._call(method, path, params, json)
        if r.status_code >= 400:
            try: d = r.json().get("detail", r.text)
            except Exception: d = r.text
            if isinstance(d, list): d = "; ".join(str(x.get("msg", x)) for x in d)
            raise _Fail(r.status_code, str(d))
        return r.json() if r.content else {}

    # -- entry point -----------------------------------------------------------------------------------------------
    def handle(self, method, path, params=None, json=None):
        params = params or {}
        try:
            return self._route(method, path, params, json or {})
        except _Fail as f: return _err(f.status, f.msg)

    def _route(self, m, path, p, body):
        parts = [x for x in path.split("/") if x]
        key = (m, parts[0] if parts else "")
        if (m, path) == ("POST", "/auth/login"): return self.login(body)
        if (m, path) == ("POST", "/auth/logout"): return Resp(200, {"ok": True, "note": "Central Server tokens are stateless and expire on their own."})
        if (m, path) == ("GET", "/health"): return self.health()
        if (m, path) == ("GET", "/overview"): return self.overview(int(p.get("days", 7)))
        if (m, path) == ("GET", "/system/status"): return self.status()
        if (m, path) == ("GET", "/system/config"): return self.config()
        if (m, path) == ("GET", "/computers"): return self.computers(p)
        if (m, path) == ("GET", "/users"): return self.users(p)
        if m == "GET" and len(parts) == 3 and parts[0] == "users" and parts[2] == "activity": return self.user_activity(parts[1], int(p.get("days", 30)))
        if (m, path) == ("GET", "/activity"): return self.activity(p)
        if (m, path) == ("GET", "/activity/export"): return self.activity_export(p)
        if m == "GET" and len(parts) == 2 and parts[0] == "activity": return Resp(200, self._ok("GET", f"/api/v1/activity/{parts[1]}"))
        if (m, path) == ("GET", "/predictions"): return self.predictions(p)
        if m == "GET" and len(parts) == 2 and parts[0] == "predictions": return self.prediction(parts[1])
        if (m, path) == ("GET", "/alerts"): return self.alerts(p)
        if m == "GET" and len(parts) == 2 and parts[0] == "alerts": return self.alert(parts[1])
        if m == "PATCH" and len(parts) == 2 and parts[0] == "alerts": return self.alert_update(parts[1], body)
        if m == "POST" and len(parts) == 3 and parts[0] == "alerts" and parts[2] == "notes": return self.alert_note(parts[1], body)
        if (m, path) == ("GET", "/admins"): return Resp(200, [{"id": self.me, "full_name": self.me}] if getattr(self, "me", None) else [])
        if (m, path) == ("GET", "/models"): return self.models()
        if (m, path) == ("GET", "/metrics"): return Resp(200, {"items": [], "note": "The Central Server stores no model evaluation results."})
        if (m, path) == ("GET", "/reports"): return Resp(200, {"types": REPORT_TYPES, "formats": FORMATS})
        if (m, path) == ("POST", "/reports/generate"): return self.report(body)
        if (m, path) == ("GET", "/audit-logs"): return self.audit(p)
        return _na(f"{m} {path}")

    # -- auth / status ---------------------------------------------------------------------------------------------
    def login(self, b):
        d = self._ok("POST", "/api/v1/auth/login", json={"username": b.get("email", ""), "password": b.get("password", "")})
        exp = (datetime.now(timezone.utc) + timedelta(seconds=int(d.get("expires_in", 1800)))).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.token = d["access_token"]; self.me = b.get("email", "")
        return Resp(200, {"access_token": d["access_token"], "token_type": "bearer", "expires_at": exp,
                          "user": {"id": self.me, "email": self.me, "full_name": self.me, "role": d.get("role", "ADMIN")}, "permissions": CENTRAL_PERMISSIONS})
    def health(self):
        d = self._ok("GET", "/health"); return Resp(200, {"status": "ok" if d.get("status") in ("ok", "healthy") else d.get("status"), **d})
    def status(self):
        s = self._ok("GET", "/system/status")
        return Resp(200, {"server": s["api"], "database": s["database"], "database_dialect": s.get("database_dialect", "unknown"), "model_loaded": s["ml_model"] == "available",
                          "model": {"name": s.get("model_name", "Rules baseline"), "version": s.get("model_version", "1.0")}, "last_event_at": _iso(s.get("last_event_at")),
                          "computers_online": s["agents_online"]})
    def config(self):
        c = self._ok("GET", "/api/v1/system/config"); return Resp(200, {"central": True, "editable": False, "config": {"dashboard_refresh_seconds": 30, "server": c["config"]}})

    # -- dashboard -------------------------------------------------------------------------------------------------
    def overview(self, days):
        s = self._ok("GET", "/api/v1/dashboard/summary", {"days": days})
        risk = s["predictions_by_risk"]; cs = s["computer_status"]
        alerts = self._ok("GET", "/api/v1/alerts", {"limit": 8})["items"]; events = self._ok("GET", "/api/v1/activity", {"limit": 8})["items"]
        k = {"registered_users": s["users_total"], "total_computers": s["computers_total"], "online_computers": cs.get("Online", 0), "offline_computers": s["computers_total"] - cs.get("Online", 0),
             "total_events": s["events_total"], "normal_detections": risk.get("LOW", 0), "suspicious_detections": risk.get("MEDIUM", 0) + risk.get("HIGH", 0),
             "open_alerts": s["open_alerts"], "high_risk_alerts": s["high_risk_alerts"]}
        return Resp(200, {"kpis": k, "alerts_by_severity": s["alerts_by_severity"], "alert_categories": s["alerts_by_event_type"], "computer_status": cs,
                          "events_by_day": s["events_by_day"], "alerts_by_day": s["alerts_by_day"],
                          "recent_alerts": [self._alert_row(a) for a in alerts], "recent_events": [self._event_row(e) for e in events]})

    # -- row mappers -----------------------------------------------------------------------------------------------
    @staticmethod
    def _event_row(e):
        return {"event_id": e["event_id"], "timestamp": _iso(e["timestamp"]), "user_id": e.get("user_id"), "computer_id": e["computer_id"], "category": e["event_type"].lower(),
                "description": f'{e["event_type"]} reported by {e["computer_id"]}', "source": e.get("agent_id"), "processing_status": e.get("processing_status")}
    @staticmethod
    def _alert_row(a):
        return {"alert_id": a["alert_id"], "created_at": _iso(a["timestamp"]), "user_id": a.get("user_id"), "computer_id": a["computer_id"], "category": a["event_type"].lower(),
                "severity": a["severity"], "risk_score": a["risk_score"], "status": a["status"], "assigned_to": a.get("assigned_analyst")}
    @staticmethod
    def _pred_row(x):
        return {"prediction_id": x["prediction_id"], "timestamp": _iso(x["timestamp"]), "user_id": x.get("user_id"), "computer_id": x.get("computer_id"), "predicted_class": x["predicted_class"],
                "risk_score": x["risk_score"], "risk_level": x["risk_level"], "reason": "; ".join(x.get("risk_reasons") or []) or "No rule triggered", "investigation_status": None}

    # -- listings --------------------------------------------------------------------------------------------------
    def computers(self, p):
        rows = self._ok("GET", "/api/v1/computers")["items"]; q = (p.get("q") or "").lower(); st = (p.get("status") or "")
        out = []
        for a in rows:
            conn = ("Online" if a["online"] else "Offline") if a["status"] == "ACTIVE" else a["status"].capitalize()
            r = {"computer_id": a["name"], "agent_id": a["computer_id"], "hostname": a["name"], "os": a["operating_system"], "ip_address": None, "agent_version": a.get("agent_version"),
                 "connection_status": conn, "agent_health": "n/a", "monitoring_enabled": a["status"] == "ACTIVE", "status": a["status"].lower(),
                 "last_heartbeat": _iso(a["last_seen"]), "last_activity": None, "registered_at": _iso(a.get("registered_at"))}
            if (not q or q in r["hostname"].lower() or q in a["computer_id"].lower()) and (not st or st == conn): out.append(r)
        ps, off = _lim(p); return Resp(200, {"items": out[off:off + ps], "total": len(out)})
    def users(self, p):
        rows = self._ok("GET", "/api/v1/users")["items"]; q = (p.get("q") or "").lower()
        out = [{"user_id": u["user_id"], "department": None, "role": None, "computer_id": None, "status": "observed", "last_activity": _iso(u["last_activity"]), "registered_at": None, "activity_count": u["activity_count"]}
               for u in rows if not q or q in u["user_id"].lower()]
        ps, off = _lim(p); return Resp(200, {"items": out[off:off + ps], "total": len(out), "departments": []})
    def user_activity(self, uid, days):
        u = self._ok("GET", f"/api/v1/users/{uid}", {"days": days}); preds = self._ok("GET", "/api/v1/predictions", {"user_id": uid, "limit": 100})["items"]
        return Resp(200, {"user_id": uid, "total_events": u["events_in_period"], "by_category": {k.lower(): v for k, v in u["by_event_type"].items()}, "risk_history": [self._pred_row(x) for x in preds]})
    def activity(self, p):
        ps, off = _lim(p)
        d = self._ok("GET", "/api/v1/activity", {"limit": ps, "offset": off, "user_id": p.get("user_id"), "computer_id": p.get("computer_id"), "event_type": (p.get("category") or "").upper(),
                                                  "start": p.get("start") if p.get("start") not in (None, "None") else None, "end": self._end(p.get("end")), "q": p.get("q")})
        return Resp(200, {"items": [self._event_row(e) for e in d["items"]], "total": d["total"]})
    @staticmethod
    def _end(e):  # the dashboard sends an inclusive end *date*; the server's end bound is exclusive
        if e in (None, "", "None"): return None
        try: return (datetime.fromisoformat(str(e)) + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
        except ValueError: return e
    def activity_export(self, p):
        r = self._call("GET", "/api/v1/activity/export", {"user_id": p.get("user_id"), "computer_id": p.get("computer_id"), "event_type": (p.get("category") or "").upper(), "start": p.get("start") if p.get("start") != "None" else None, "end": self._end(p.get("end"))})
        if r.status_code >= 400: return _err(r.status_code, r.text)
        return Resp(200, None, r.content, "text/csv")
    def predictions(self, p):
        ps, off = _lim(p); cls = p.get("predicted_class")
        d = self._ok("GET", "/api/v1/predictions", {"limit": ps, "offset": off, "user_id": p.get("user_id"), "risk_level": p.get("risk_level"), "predicted_class": cls})
        return Resp(200, {"items": [self._pred_row(x) for x in d["items"]], "total": d["total"]})
    def prediction(self, pid):
        x = self._ok("GET", f"/api/v1/predictions/{pid}"); rule = x["model_name"] == "Rules baseline"
        note = ("Risk score is rule points on a 0-100 scale from the transparent rules baseline. It is NOT machine learning and NOT a probability." if rule else
                "Class is the configured model's label; the score combines rule points. Neither is a calibrated probability.")
        return Resp(200, {**self._pred_row(x), "model_name": x["model_name"], "model_version": x["model_version"], "score_note": note, "indicators": [], "features": {},
                          "recommendation": "Indicator for human review only. Verify context with the user's supervisor before any action; no automatic action is taken."})
    def alerts(self, p):
        ps, off = _lim(p)
        d = self._ok("GET", "/api/v1/alerts", {"limit": ps, "offset": off, "status": p.get("status"), "severity": p.get("severity"), "q": p.get("q")})
        return Resp(200, {"items": [self._alert_row(a) for a in d["items"]], "total": d["total"]})
    def alert(self, aid):
        a = self._ok("GET", f"/api/v1/alerts/{aid}")
        row = {**self._alert_row(a), "assigned_name": a.get("assigned_analyst"), "description": a["reason"], "resolution_reason": None}
        pred = None
        if a.get("prediction_id"):
            pred = {"reason": a["reason"], "indicators": []}
        rel = self._ok("GET", "/api/v1/activity", {"limit": 25, "user_id": a.get("user_id"), "computer_id": a["computer_id"]})["items"]
        hist = self._ok("GET", "/api/v1/audit-logs", {"resource": aid, "limit": 100})["items"]
        return Resp(200, {"alert": row, "prediction": pred, "related_events": [self._event_row(e) for e in rel],
                          "notes": [{"created_at": _iso(n["created_at"]), "author": n["author"], "note": n["note"]} for n in a["notes"]],
                          "history": [{"timestamp": _iso(h["created_at"]), "actor": h["actor"], "action": h["action"], "result": "success", "meta": h["details"]} for h in hist], "assignments": []})
    def alert_update(self, aid, b):
        body = {"status": str(b["status"]).upper()}
        if b.get("assigned_to"): body["assigned_analyst"] = str(b["assigned_to"])
        if b.get("resolution_reason"): body["resolution_reason"] = b["resolution_reason"]
        return Resp(200, self._ok("PATCH", f"/api/v1/alerts/{aid}", json=body))
    def alert_note(self, aid, b): return Resp(200, self._ok("POST", f"/api/v1/alerts/{aid}/notes", json={"note": b["note"]}))
    def models(self):
        a = self._ok("GET", "/api/v1/models/active"); m = self._ok("GET", "/api/v1/models")["items"][0]
        return Resp(200, {"active": {"name": a["name"], "version": m["version"]}, "model_file_loaded": a["available"], "load_error": a.get("load_error")})
    def audit(self, p):
        ps, off = _lim(p)
        d = self._ok("GET", "/api/v1/audit-logs", {"limit": ps, "offset": off, "action": p.get("action"), "actor": p.get("actor"), "start": p.get("start"), "end": self._end(p.get("end"))})
        items = [{"id": x["id"], "timestamp": _iso(x["created_at"]), "administrator_id": None, "actor": x["actor"], "action": x["action"], "target": x["resource"],
                  "result": "failed" if x["action"].endswith("FAILED") else "success", "meta": x["details"], "source_ip": None} for x in d["items"]]
        if p.get("result"): items = [i for i in items if i["result"] == p["result"]]
        return Resp(200, {"items": items, "total": d["total"], "actions": d["actions"]})

    # -- reports (built from stored Central data; the server audits REPORT_SUMMARY / REPORT_EXPORT) -------------------
    def report(self, b):
        rt, fmt = b["report_type"], b["format"]
        if rt not in {t["id"] for t in REPORT_TYPES} or fmt not in FORMATS: return _err(400, "Unsupported report type or format")
        start, end = b.get("start"), b.get("end")
        lo = _dt(f"{start}T00:00:00+00:00") if start else None; hi = _dt(f"{end}T00:00:00+00:00") + timedelta(days=1) if end else None
        summ = self._ok("GET", "/api/v1/reports/summary"); exp = self._ok("GET", "/api/v1/reports/export", {"limit": 10000})["items"]
        al = [a for a in exp if (not lo or _dt(a["created_at"]) >= lo) and (not hi or _dt(a["created_at"]) < hi)
              and (not b.get("user_id") or a.get("user_id") == b["user_id"]) and (not b.get("computer_id") or a.get("computer_id") == b["computer_id"])]
        comps = self.computers({"page_size": 1000}).json()["items"]
        summary = {"alerts_in_period": len(al), "events_total": summ.get("events_total"), "computers_total": summ.get("computers_total"), "alerts_open": summ.get("alerts_open"),
                   "high_risk_alerts": summ.get("high_risk_alerts"), "source": "Central Server stored data"}
        tables = {"security_summary": {"alerts": al, "computers": comps}, "alerts": {"alerts": al}, "computers": {"computers": comps}}[rt]
        rep = {"title": dict((t["id"], t["title"]) for t in REPORT_TYPES)[rt], "generated_at": summ.get("generated_at") or datetime.now(timezone.utc).isoformat(), "start": start, "end": end,
               "generated_by": summ.get("generated_by", getattr(self, "me", "")), "summary": summary, "tables": tables}
        data = {"csv": export.to_csv, "json": export.to_json, "pdf": export.to_pdf}[fmt](rep)
        return Resp(200, None, data, {"csv": "text/csv", "json": "application/json", "pdf": "application/pdf"}[fmt])


class _Fail(Exception):
    def __init__(self, status, msg): super().__init__(msg); self.status, self.msg = status, msg
