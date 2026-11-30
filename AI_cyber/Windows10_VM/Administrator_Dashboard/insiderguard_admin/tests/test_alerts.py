import pytest
from datetime import timedelta
from database.connection import SessionLocal
from database.models import ActivityLog, utcnow


@pytest.fixture(scope="module")
def alert_id(client, H, trained_model):
    now = utcnow()
    with SessionLocal() as db:  # fixture data for the detection-window test only
        for i in range(30):
            db.add(ActivityLog(event_id=f"t-base-{i}", timestamp=now - timedelta(days=3, hours=i), user_id="U-900", computer_id="LAB-PC-01", category="file_access"))
        for i in range(40):
            for cat in ("usb_connection", "sensitive_access", "external_connection", "after_hours", "login_failure", "login_success", "file_access", "data_transfer"):
                db.add(ActivityLog(event_id=f"t-{cat}-{i}", timestamp=now - timedelta(minutes=i), user_id="U-900", computer_id="LAB-PC-01", category=cat, details={"bytes_mb": 50}))
        db.commit()
    r = client.post("/detection/run/U-900", headers=H["analyst"])
    assert r.status_code == 200, r.text
    assert r.json()["prediction"]["predicted_class"] == "Potential Insider Threat"
    assert r.json()["alert"] is not None
    return r.json()["alert"]["alert_id"]


def test_alert_created_not_punitive(client, H, alert_id):
    a = client.get(f"/alerts/{alert_id}", headers=H["analyst"]).json()
    assert a["alert"]["status"] == "NEW" and "not proof" in a["alert"]["description"]
    assert a["prediction"]["indicators"]


def test_no_duplicate_open_alert(client, H, alert_id):
    r = client.post("/detection/run/U-900", headers=H["analyst"]).json()
    assert r["alert"] is None


def test_assign_note_status_flow(client, H, alert_id):
    me = client.get("/auth/me", headers=H["analyst"]).json()["id"]
    assert client.patch(f"/alerts/{alert_id}", json={"assigned_to": me, "status": "INVESTIGATING"}, headers=H["analyst"]).json()["status"] == "INVESTIGATING"
    assert client.post(f"/alerts/{alert_id}/notes", json={"note": "Checked with PI"}, headers=H["analyst"]).status_code == 201
    assert client.patch(f"/alerts/{alert_id}", json={"status": "FALSE_POSITIVE"}, headers=H["analyst"]).status_code == 422
    r = client.patch(f"/alerts/{alert_id}", json={"status": "FALSE_POSITIVE", "resolution_reason": "Approved data export"}, headers=H["analyst"])
    assert r.json()["status"] == "FALSE_POSITIVE"
    d = client.get(f"/alerts/{alert_id}", headers=H["analyst"]).json()
    assert len(d["notes"]) == 1 and len(d["assignments"]) == 1
    acts = [h["action"] for h in d["history"]]
    assert "alert_status_change" in acts and "alert_note" in acts and "alert_assign" in acts


def test_auditor_cannot_change_alert(client, H, alert_id):
    assert client.patch(f"/alerts/{alert_id}", json={"status": "NEW"}, headers=H["auditor"]).status_code == 403


def test_filters_and_invalid_status(client, H, alert_id):
    assert client.get("/alerts", params={"status": "FALSE_POSITIVE"}, headers=H["auditor"]).json()["total"] >= 1
    assert client.patch(f"/alerts/{alert_id}", json={"status": "BANNED"}, headers=H["analyst"]).status_code == 422
    assert client.get("/alerts/ALT-NOPE", headers=H["analyst"]).status_code == 404


def test_predict_endpoint_validates_features(client, H, trained_model):
    assert client.post("/predict", json={"user_id": "U-1", "features": {"bogus": 1}}, headers=H["analyst"]).status_code == 422
    assert client.post("/predict", json={"user_id": "U-1", "features": {"usb_events": -1}}, headers=H["analyst"]).status_code == 422
    r = client.post("/predict", json={"user_id": "U-1", "features": {"usb_events": 1, "login_count": 2}}, headers=H["analyst"])
    assert r.status_code == 200 and r.json()["prediction"]["score_type"] == "uncalibrated_model_score"
