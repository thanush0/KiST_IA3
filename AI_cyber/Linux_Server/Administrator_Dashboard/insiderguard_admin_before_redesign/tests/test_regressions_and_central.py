"""Regression tests from the InsiderGuard AI validation audit + Central-mode adapter tests (Central Server responses are MOCKED here;
the live cross-component run is integration/e2e_full.py)."""
import json, subprocess, sys, os, pathlib
import numpy as np, pandas as pd
import pytest
from services import central_adapter as ca

# ------------------------------------------------------------------ backend regressions
def test_offset_timestamp_is_converted_to_utc_not_relabelled(client, H):
    k = client.post("/computers", json={"computer_id": "LAB-TZ-01", "hostname": "tz"}, headers=H["secadmin"]).json()["agent_api_key"]
    ev = {"events": [{"event_id": "evt-tz-1", "user_id": "U-TZ", "category": "usb_connection", "description": "x", "timestamp": "2026-01-10T12:00:00+05:30"}]}
    assert client.post("/activity", json=ev, headers={"X-Agent-Key": k}).json()["accepted"] == 1
    ts = client.get("/activity/evt-tz-1", headers=H["analyst"]).json()["timestamp"]
    assert ts.startswith("2026-01-10T06:30:00"), ts     # 12:00+05:30 == 06:30 UTC (was stored as 12:00)

def test_training_selects_on_training_cv_and_runs_on_synthetic_data(tmp_path):
    """SYNTHETIC random data: validates pipeline mechanics only. The numbers it prints mean nothing about real detection quality."""
    from backend.detection import FEATURES
    rng = np.random.default_rng(1); n = 200
    df = pd.DataFrame(rng.poisson(3, (n, len(FEATURES))), columns=FEATURES); df["label"] = (df[FEATURES[0]] + rng.normal(0, 1, n) > 4).astype(int)
    csv = tmp_path / "synthetic.csv"; df.to_csv(csv, index=False)
    root = pathlib.Path(__file__).resolve().parents[1]
    env = {**os.environ, "IG_DATABASE_URL": f"sqlite:///{tmp_path}/m.db", "IG_MODEL_PATH": str(tmp_path / "m.joblib"), "IG_SECRET_KEY": "k" * 48}
    r = subprocess.run([sys.executable, str(root / "scripts/train_models.py"), "--csv", str(csv), "--activate-best"], cwd=root, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-500:]
    assert "Activated" in r.stdout and (tmp_path / "m.joblib").exists()
    src = (root / "scripts/train_models.py").read_text()
    assert "cross_val_score(mk(), Xtr, ytr" in src and 'cv_scores["mean"]' in src      # no selection on the hold-out set

# ------------------------------------------------------------------ central adapter (mocked Central)
class FakeResp:
    def __init__(self, status, data): self.status_code, self._d = status, data; self.content = json.dumps(data).encode(); self.text = json.dumps(data); self.headers = {}
    def json(self): return self._d
class FakeSession:
    def __init__(self, routes): self.routes, self.calls = routes, []
    def request(self, method, url, headers=None, params=None, json=None, timeout=None):
        self.calls.append((method, url.split("/api/v1")[-1], params, json, headers))
        key = (method, url.split("/api/v1")[-1])
        v = self.routes.get(key, (404, {"detail": "Not Found"})); return FakeResp(*v)

def central(routes, token="tok"): return ca.Central("http://central", token, session=FakeSession(routes))

def test_login_maps_username_and_exposes_only_supported_permissions():
    c = central({("POST", "/auth/login"): (200, {"access_token": "T", "expires_in": 28800, "role": "ADMIN"})})
    r = c.handle("POST", "/auth/login", json={"email": "alice", "password": "pw"}); d = r.json()
    assert r.status_code == 200 and d["access_token"] == "T" and d["user"]["role"] == "ADMIN"
    assert c.s.calls[0][3] == {"username": "alice", "password": "pw"}
    assert not {"manage_users", "manage_computers", "view_config", "run_detection", "view_behaviour"} & set(d["permissions"])

def test_central_error_is_surfaced_not_masked():
    c = central({("POST", "/auth/login"): (401, {"detail": "Invalid username or password"})})
    r = c.handle("POST", "/auth/login", json={"email": "a", "password": "b"}); assert r.status_code == 401 and "Invalid username" in r.json()["error"]

def test_unsupported_features_are_reported_not_faked():
    c = central({})
    for m, p in [("GET", "/users/u1/behaviour"), ("PATCH", "/system/config"), ("POST", "/computers"), ("POST", "/detection/run/u1"), ("GET", "/metrics/anything")]:
        assert c.handle(m, p).status_code == 501, p
    assert c.handle("GET", "/metrics").json()["items"] == []       # no fabricated evaluation metrics

def test_pagination_and_filters_are_translated_and_empty_text_is_dropped():
    c = central({("GET", "/alerts"): (200, {"items": [], "total": 0})})
    c.handle("GET", "/alerts", {"page": 3, "page_size": 25, "severity": "high", "status": "", "q": "x"})
    method, path, params, *_ = c.s.calls[0]
    assert params == {"limit": 25, "offset": 50, "severity": "high", "q": "x"}

def test_end_date_is_inclusive_for_the_dashboard():
    assert ca.Central._end("2026-03-05") == "2026-03-06T00:00:00Z" and ca.Central._end("None") is None

def test_prediction_detail_never_calls_rule_points_a_probability():
    pred = {"prediction_id": "p", "timestamp": "2026-01-01T00:00:00Z", "user_id": "u", "computer_id": "c", "predicted_class": "Suspicious Activity", "risk_score": 35, "risk_level": "MEDIUM",
            "risk_reasons": ["x"], "model_name": "Rules baseline", "model_version": "1.0"}
    d = central({("GET", "/predictions/p"): (200, pred)}).handle("GET", "/predictions/p").json()
    assert d["risk_score"] == 35 and "NOT machine learning" in d["score_note"] and "NOT a probability" in d["score_note"]

def test_report_rejects_unknown_type_and_filters_by_period():
    routes = {("GET", "/reports/summary"): (200, {"events_total": 5, "computers_total": 1, "alerts_open": 1, "generated_by": "a", "generated_at": "t"}),
              ("GET", "/reports/export"): (200, {"items": [{"alert_id": "OLD", "created_at": "2026-01-01T00:00:00+00:00"}, {"alert_id": "NEW", "created_at": "2026-03-02T00:00:00+00:00"}]}),
              ("GET", "/computers"): (200, {"items": []})}
    c = central(routes)
    assert c.handle("POST", "/reports/generate", json={"report_type": "bogus", "format": "csv"}).status_code == 400
    out = c.handle("POST", "/reports/generate", json={"report_type": "alerts", "format": "csv", "start": "2026-03-01", "end": "2026-03-31"})
    assert b"NEW" in out.content and b"OLD" not in out.content

def test_token_is_sent_as_bearer_only_when_present():
    c = central({("GET", "/activity"): (200, {"items": [], "total": 0})}, token=None); c.handle("GET", "/activity", {})
    assert "Authorization" not in c.s.calls[0][4]
