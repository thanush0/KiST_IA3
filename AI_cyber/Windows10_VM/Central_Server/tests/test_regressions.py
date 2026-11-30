"""Regression tests for defects found during the InsiderGuard AI validation audit (see validation report)."""
import json, uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import Base, engine, SessionLocal
from app.models import Agent, Admin, AuditLog
from app.security import hash_password
from app.config import settings

PW = "StrongTestPass!234"

@pytest.fixture(scope="module")
def c():
    Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add(Admin(username="ra", password_hash=hash_password(PW), role="ADMIN")); db.commit()
    with TestClient(app) as cl:
        yield cl

def ah(c):
    r = c.post("/api/v1/auth/login", json={"username": "ra", "password": PW}); assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["access_token"]}

def enroll(c, host="RA-HOST"):
    r = c.post("/api/v1/agents/register", json={"hostname": host, "operating_system": "Linux"}); assert r.status_code == 200
    d = r.json(); d["h"] = {"Authorization": "Bearer " + d["token"]}; d["host"] = host; return d

def ev(a, **kw):
    e = {"event_id": "ra-" + uuid.uuid4().hex, "agent_id": a["agent_id"], "computer_id": a["host"], "user_id": "u1",
         "timestamp": datetime.now(timezone.utc).isoformat(), "event_type": "SYSTEM_ACTIVITY", "metadata": {}}
    e.update(kw); return e

# --- SRV-001: naive/aware datetime comparison made GET /api/v1/agents return HTTP 500
def test_agents_listing_returns_200_with_aware_timestamps(c):
    enroll(c)
    r = c.get("/api/v1/agents", headers=ah(c)); assert r.status_code == 200, r.text
    item = r.json()["items"][0]
    assert item["online"] is True and item["last_seen"].endswith(("Z", "+00:00"))
    assert r.json()["total"] >= 1

# --- INT-002: duplicate resend must be acknowledged, else the agent re-sends forever
def test_duplicate_events_are_acknowledged(c):
    a = enroll(c); e = ev(a)
    r1 = c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [e]}).json()
    r2 = c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [e]}).json()
    assert r1["accepted_event_ids"] == [e["event_id"]] and r1["acknowledged_event_ids"] == [e["event_id"]]
    assert r2["accepted_event_ids"] == [] and r2["duplicate_event_ids"] == [e["event_id"]]
    assert r2["acknowledged_event_ids"] == [e["event_id"]] and r2["duplicate_count"] == 1

def test_duplicate_within_same_batch(c):
    a = enroll(c); e = ev(a)
    r = c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [e, e]}).json()
    assert r["accepted_event_ids"] == [e["event_id"]] and r["duplicate_event_ids"] == [e["event_id"]]

# --- INT-003: modest clock skew must not reject a whole batch; large future still rejected
def test_clock_skew_tolerance(c):
    a = enroll(c)
    near = ev(a, timestamp=(datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat())
    assert c.post("/api/v1/activity", headers=a["h"], json=near).status_code == 200
    far = ev(a, timestamp=(datetime.now(timezone.utc) + timedelta(hours=2)).isoformat())
    assert c.post("/api/v1/activity", headers=a["h"], json=far).status_code == 422

def test_timestamp_with_offset_is_normalised_to_utc(c):
    a = enroll(c)
    ts = datetime.now(timezone(timedelta(hours=5, minutes=30))) - timedelta(minutes=1)
    e = ev(a, timestamp=ts.isoformat())
    assert c.post("/api/v1/activity", headers=a["h"], json=e).status_code == 200
    got = c.get(f"/api/v1/activity/{e['event_id']}", headers=ah(c)).json()["timestamp"]
    assert abs((datetime.fromisoformat(got.replace("Z", "+00:00")) - ts).total_seconds()) < 1

# --- ownership / validation (negative tests)
def test_event_for_other_agent_or_computer_rejected(c):
    a, b = enroll(c, "RA-A"), enroll(c, "RA-B")
    assert c.post("/api/v1/activity", headers=a["h"], json=ev(b)).status_code == 403        # other agent's id
    assert c.post("/api/v1/activity", headers=a["h"], json=ev(a, computer_id="RA-B")).status_code == 403
    assert c.post("/api/v1/activity", headers=a["h"], json=ev(a, event_type="NOT_A_TYPE")).status_code == 422
    assert c.post("/api/v1/activity", headers=a["h"], json=ev(a, extra_field=1)).status_code == 422

def test_batch_limit_and_bad_token(c):
    a = enroll(c)
    assert c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [ev(a) for _ in range(settings.max_batch_size + 1)]}).status_code == 413
    assert c.post("/api/v1/activity/batch", headers={"Authorization": "Bearer nope"}, json={"events": [ev(a)]}).status_code == 401
    assert c.post("/api/v1/activity/batch", headers=a["h"], json={"events": []}).status_code == 422

# --- token lifecycle: revoke, rotate, expire
def test_revoked_rotated_and_expired_tokens(c):
    a = enroll(c, "RA-TOK"); H = ah(c)
    assert c.post("/api/v1/agents/heartbeat", headers=a["h"], json={}).status_code == 200
    new = c.post(f"/api/v1/agents/{a['agent_id']}/rotate-token", headers=H).json()["token"]
    assert c.post("/api/v1/agents/heartbeat", headers=a["h"], json={}).status_code == 401           # old token dead
    nh = {"Authorization": "Bearer " + new}
    assert c.post("/api/v1/agents/heartbeat", headers=nh, json={}).status_code == 200
    # expiry (SRV-004: AGENT_TOKEN_TTL_DAYS was never enforced)
    with SessionLocal() as db:
        ag = db.get(Agent, a["agent_id"]); ag.token_issued_at = datetime.now(timezone.utc) - timedelta(days=settings.agent_token_ttl_days + 1); db.commit()
    assert c.post("/api/v1/agents/heartbeat", headers=nh, json={}).status_code == 401
    c.post(f"/api/v1/agents/{a['agent_id']}/rotate-token", headers=H)  # rotation restarts the clock
    c.patch(f"/api/v1/agents/{a['agent_id']}/status", headers=H, json={"status": "REVOKED"})
    assert c.post("/api/v1/agents/heartbeat", headers=nh, json={}).status_code == 401

# --- SRV-005/006: investigation notes retrievable + admin actions audited
def test_notes_persist_and_admin_actions_are_audited(c):
    a = enroll(c, "RA-ALERT"); H = ah(c)
    e = ev(a, event_type="DATA_TRANSFER", metadata={"data_transfer_mb": 900})
    assert c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [e]}).status_code == 200
    al = [x for x in c.get("/api/v1/alerts", headers=H).json()["items"] if x["event_id"] == e["event_id"]][0]
    assert al["severity"] in ("MEDIUM", "HIGH")
    assert c.patch(f"/api/v1/alerts/{al['alert_id']}", headers=H, json={"status": "investigating", "assigned_analyst": "ana"}).status_code == 200
    assert c.post(f"/api/v1/alerts/{al['alert_id']}/notes", headers=H, json={"note": "Checked with PI; transfer expected."}).status_code == 200
    notes = c.get(f"/api/v1/alerts/{al['alert_id']}/notes", headers=H).json()["items"]
    assert [n["note"] for n in notes] == ["Checked with PI; transfer expected."] and notes[0]["author"] == "ra"
    d = c.get(f"/api/v1/alerts/{al['alert_id']}", headers=H).json()
    assert d["status"] == "INVESTIGATING" and d["assigned_analyst"] == "ana" and len(d["notes"]) == 1
    assert c.patch(f"/api/v1/alerts/{al['alert_id']}", headers=H, json={"status": "bogus"}).status_code == 400
    c.get("/api/v1/reports/summary", headers=H); c.get("/api/v1/reports/export", headers=H)
    actions = {x["action"] for x in c.get("/api/v1/audit-logs?limit=500", headers=H).json()["items"]}
    assert {"ADMIN_LOGIN", "UPDATE_ALERT", "ADD_ALERT_NOTE", "REPORT_SUMMARY", "REPORT_EXPORT", "REGISTER"} <= actions

def test_failed_login_is_audited_and_never_logs_password(c):
    r = c.post("/api/v1/auth/login", json={"username": "ra", "password": "wrong-password-XYZ"}); assert r.status_code == 401
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter_by(action="ADMIN_LOGIN_FAILED").all()
        assert rows and "wrong-password-XYZ" not in json.dumps([x.details for x in rows])

def test_admin_endpoints_reject_agent_token_and_anonymous(c):
    a = enroll(c)
    for path in ["/api/v1/alerts", "/api/v1/agents", "/api/v1/audit-logs", "/api/v1/reports/export", "/api/v1/computers", "/api/v1/users", "/api/v1/models/metrics", "/system/status"]:
        assert c.get(path).status_code == 401, path
        assert c.get(path, headers=a["h"]).status_code == 401, path   # an agent token is not an admin token

def test_every_listed_admin_endpoint_returns_200(c):
    H = ah(c)
    for p in ["/api/v1/agents", "/api/v1/computers", "/api/v1/users", "/api/v1/activity", "/api/v1/predictions", "/api/v1/alerts",
              "/api/v1/dashboard/overview", "/api/v1/dashboard/activity-trends", "/api/v1/dashboard/alert-summary", "/api/v1/models",
              "/api/v1/models/active", "/api/v1/models/metrics", "/api/v1/reports/summary", "/api/v1/reports/export", "/api/v1/audit-logs", "/system/status"]:
        assert c.get(p, headers=H).status_code == 200, p
    m = c.get("/api/v1/models/metrics", headers=H).json()
    assert m["evaluation_metrics"] is None and m["calibrated_probability_available"] is False   # no fabricated metrics

def test_expired_and_tampered_admin_tokens_rejected(c):
    from app.security import issue_admin_token
    import time
    good = ah(c)["Authorization"][7:]
    payload, sig = good.split(".", 1)
    assert c.get("/api/v1/alerts", headers={"Authorization": f"Bearer {payload}.{'0'*64}"}).status_code == 401
    import app.security as sec
    real = time.time
    sec.time.time = lambda: real() + 9 * 3600
    try: assert c.get("/api/v1/alerts", headers={"Authorization": "Bearer " + good}).status_code == 401
    finally: sec.time.time = real

def test_enrollment_secret_is_enforced_when_configured(c, monkeypatch):
    monkeypatch.setattr(settings, "agent_enrollment_secret", "x" * 24)
    body = {"hostname": "RA-ENR", "operating_system": "Linux"}
    assert c.post("/api/v1/agents/register", json=body).status_code == 403
    assert c.post("/api/v1/agents/register", json=body, headers={"X-Enrollment-Code": "wrong"}).status_code == 403
    assert c.post("/api/v1/agents/register", json=body, headers={"X-Enrollment-Code": "x" * 24}).status_code == 200

def test_startup_refuses_insecure_secrets(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "CHANGE-ME-TO-A-LONG-RANDOM-SECRET")
    with pytest.raises(RuntimeError):
        with TestClient(app): pass
    monkeypatch.setattr(settings, "secret_key", "k" * 40)
    monkeypatch.setattr(settings, "agent_enrollment_secret", "SET-A-LONG-ENROLLMENT-SECRET")
    with pytest.raises(RuntimeError):
        with TestClient(app): pass

def test_rate_limit_on_login(c):
    from app import main
    main._rate_buckets.clear()
    codes = [c.post("/api/v1/auth/login", json={"username": "ra", "password": "bad"}).status_code for _ in range(12)]
    assert 429 in codes
    main._rate_buckets.clear()

# --- additive endpoints used by the Administrator System
def test_dashboard_summary_filters_and_exports(c):
    H = ah(c); a = enroll(c, "RA-SUM")
    e = ev(a, event_type="DATA_TRANSFER", metadata={"data_transfer_mb": 900}, user_id="u-sum")
    c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [e]})
    s = c.get("/api/v1/dashboard/summary?days=7", headers=H).json()
    assert s["events_in_period"] >= 1 and sum(s["predictions_by_risk"].values()) >= 1 and s["computers_total"] >= 1 and s["users_total"] >= 1
    assert c.get("/api/v1/dashboard/summary").status_code == 401
    assert c.get("/api/v1/predictions?user_id=u-sum&risk_level=high", headers=H).json()["total"] >= 0
    assert c.get("/api/v1/alerts?q=RA-SUM", headers=H).json()["total"] >= 1
    assert c.get("/api/v1/alerts?q=zzz-no-match", headers=H).json()["total"] == 0
    assert c.get("/api/v1/activity?q=DATA_TRANSFER&user_id=u-sum", headers=H).json()["total"] == 1
    assert c.get("/api/v1/activity?start=2999-01-01T00:00:00Z", headers=H).json()["total"] == 0
    u = c.get("/api/v1/users/u-sum?days=30", headers=H).json(); assert u["by_event_type"] == {"DATA_TRANSFER": 1}
    csvtxt = c.get("/api/v1/activity/export?user_id=u-sum", headers=H); assert csvtxt.headers["content-type"].startswith("text/csv") and "DATA_TRANSFER" in csvtxt.text
    assert c.get("/api/v1/activity/export").status_code == 401
    al = c.get("/api/v1/audit-logs?action=ACTIVITY_EXPORT", headers=H).json(); assert al["total"] >= 1 and "ACTIVITY_EXPORT" in al["actions"]
    assert c.get("/api/v1/system/config", headers=H).json()["editable"] is False and c.get("/api/v1/system/config").status_code == 401

def test_csv_export_neutralises_formula_injection(c):
    from app.main import _csv_safe
    assert _csv_safe("=cmd|' /C calc'!A0").startswith("'") and _csv_safe("normal") == "normal" and _csv_safe(None) == ""

# --- DET-001: the real lab agent can never emit a rule score >= 40, so no alert was ever possible from genuine telemetry
def test_real_agent_login_activity_event_raises_an_alert(c):
    a = enroll(c, "RA-LOGIN"); H = ah(c)
    e = ev(a, event_type="LOGIN_ACTIVITY", user_id="usr_abc",
           metadata={"interval_counts": {"login_success": 0, "login_failure": 6}, "source_status": "best_effort_os_logs", "supported_source_count": 1})
    assert c.post("/api/v1/activity/batch", headers=a["h"], json={"events": [e]}).status_code == 200
    al = [x for x in c.get("/api/v1/alerts", headers=H).json()["items"] if x["event_id"] == e["event_id"]]
    assert al and al[0]["severity"] == "MEDIUM" and "login failures" in al[0]["reason"].lower()
    quiet = ev(a, event_type="LOGIN_ACTIVITY", metadata={"interval_counts": {"login_success": 4, "login_failure": 1}})
    c.post("/api/v1/activity", headers=a["h"], json=quiet)
    assert not [x for x in c.get("/api/v1/alerts", headers=H).json()["items"] if x["event_id"] == quiet["event_id"]]
