import pytest


@pytest.fixture(scope="module")
def agent(client, H):
    r = client.post("/computers", json={"computer_id": "LAB-PC-01", "hostname": "lab01", "os": "Ubuntu 22.04"}, headers=H["secadmin"])
    assert r.status_code == 201
    return {"X-Agent-Key": r.json()["agent_api_key"]}


def test_register_duplicate_and_validation(client, H, agent):
    assert client.post("/computers", json={"computer_id": "LAB-PC-01", "hostname": "z"}, headers=H["secadmin"]).status_code == 409
    r = client.post("/computers", json={"computer_id": "bad id!", "hostname": "z"}, headers=H["secadmin"])
    assert r.status_code == 422 and "details" in r.json()


def test_api_key_never_listed(client, H, agent):
    items = client.get("/computers", headers=H["super"]).json()["items"]
    assert all("api_key_hash" not in i and "agent_api_key" not in i for i in items)


def test_heartbeat_and_status(client, H, agent):
    assert client.post("/agents/heartbeat", json={"agent_health": "ok", "agent_version": "1.2"}, headers=agent).json()["ok"]
    c = client.get("/computers/LAB-PC-01", headers=H["super"]).json()
    assert c["connection_status"] == "Online" and c["agent_version"] == "1.2"
    assert client.post("/agents/heartbeat", json={}, headers={"X-Agent-Key": "nope"}).status_code == 401


def test_ingest_dedupe_and_privacy(client, H, agent):
    ev = {"events": [{"event_id": "evt-0001", "user_id": "U-100", "category": "usb_connection", "description": "USB attached"}]}
    assert client.post("/activity", json=ev, headers=agent).json()["accepted"] == 1
    assert client.post("/activity", json=ev, headers=agent).json()["duplicates"] == 1
    bad = {"events": [{"user_id": "U-100", "category": "file_access", "details": {"password": "hunter2"}}]}
    assert client.post("/activity", json=bad, headers=agent).status_code == 422
    assert client.post("/activity", json={"events": [{"user_id": "U-100", "category": "bogus"}]}, headers=agent).status_code == 422


def test_activity_list_filter_export(client, H, agent):
    r = client.get("/activity", params={"user_id": "U-100", "category": "usb_connection"}, headers=H["analyst"]).json()
    assert r["total"] == 1 and r["items"][0]["computer_id"] == "LAB-PC-01"
    csv = client.get("/activity/export", headers=H["analyst"])
    assert csv.status_code == 200 and "evt-0001" in csv.text
    assert client.get("/activity/evt-0001", headers=H["analyst"]).json()["user_id"] == "U-100"


def test_pause_monitoring_blocks_ingest(client, H, agent):
    client.patch("/computers/LAB-PC-01", json={"monitoring_enabled": False}, headers=H["secadmin"])
    r = client.post("/activity", json={"events": [{"user_id": "U-100", "category": "login_success"}]}, headers=agent).json()
    assert r["accepted"] == 0
    client.patch("/computers/LAB-PC-01", json={"monitoring_enabled": True}, headers=H["secadmin"])


def test_revoked_agent_rejected(client, H):
    k = client.post("/computers", json={"computer_id": "LAB-PC-REV", "hostname": "r"}, headers=H["secadmin"]).json()["agent_api_key"]
    client.patch("/computers/LAB-PC-REV", json={"status": "revoked"}, headers=H["secadmin"])
    assert client.post("/agents/heartbeat", json={}, headers={"X-Agent-Key": k}).status_code == 401


def test_user_crud(client, H):
    assert client.post("/users", json={"user_id": "U-100", "department": "Genomics", "computer_id": "LAB-PC-01"}, headers=H["secadmin"]).status_code == 201
    assert client.post("/users", json={"user_id": "U-100"}, headers=H["secadmin"]).status_code == 409
    assert client.post("/users", json={"user_id": "U-101", "computer_id": "NOPE"}, headers=H["secadmin"]).status_code == 422
    assert client.patch("/users/U-100", json={"department": "Imaging"}, headers=H["secadmin"]).json()["department"] == "Imaging"
    assert client.get("/users", params={"department": "Imaging"}, headers=H["analyst"]).json()["total"] == 1
    assert client.get("/users/U-100/activity", headers=H["analyst"]).json()["total_events"] >= 1


def test_config_validation(client, H):
    r = client.patch("/system/config", json={"values": {"risk_medium_threshold": 0.9}}, headers=H["super"])
    assert r.status_code == 422
    assert client.patch("/system/config", json={"values": {"nope": 1}}, headers=H["super"]).status_code == 422
    assert client.get("/system/config", headers=H["auditor"]).status_code == 200


def test_health_and_status_without_model(client, H):
    assert client.get("/health").json()["database"] is True
    assert client.get("/system/status", headers=H["auditor"]).json()["server"] == "healthy"


def test_predict_without_model_is_503_not_fake(client, H):
    import os
    p = os.environ["IG_MODEL_PATH"]
    if os.path.exists(p): os.remove(p)
    r = client.post("/predict", json={"user_id": "U-100", "features": {"usb_events": 5}}, headers=H["analyst"])
    assert r.status_code == 503
