import os, uuid
from fastapi.testclient import TestClient
from app.main import app
from app.db import Base, engine, SessionLocal
from app.models import Agent, Admin, Activity, Prediction, Alert
from app.security import hash_password
import pytest

@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add(Admin(username="testadmin",password_hash=hash_password("StrongTestPass!234"),role="ADMIN")); db.commit()
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)

def admin_headers(c):
    r=c.post("/api/v1/auth/login",json={"username":"testadmin","password":"StrongTestPass!234"})
    assert r.status_code==200
    return {"Authorization":"Bearer "+r.json()["access_token"]}

def enroll(c):
    r=c.post("/api/v1/agents/register",json={"hostname":"LAB-TEST-01","operating_system":"Linux","agent_version":"1.0.0"})
    assert r.status_code==200
    return r.json()

def test_health(client):
    r=client.get("/health")
    assert r.status_code==200 and r.json()["database_connected"]

def test_register_and_heartbeat(client):
    a=enroll(client)
    r=client.post("/api/v1/agents/heartbeat",headers={"Authorization":"Bearer "+a["token"]},json={"agent_id":a["agent_id"]})
    assert r.status_code==200 and r.json()["accepted"]

def test_batch_deduplicates_and_creates_alert(client):
    a=enroll(client); headers={"Authorization":"Bearer "+a["token"]}
    event={"event_id":"evt-"+uuid.uuid4().hex,"agent_id":a["agent_id"],"computer_id":"LAB-TEST-01","user_id":"user-01","timestamp":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),"event_type":"DATA_TRANSFER","metadata":{"data_transfer_mb":700}}
    r=client.post("/api/v1/activity/batch",headers=headers,json={"events":[event]})
    assert r.status_code==200 and event["event_id"] in r.json()["accepted_event_ids"]
    r2=client.post("/api/v1/activity/batch",headers=headers,json={"events":[event]})
    assert r2.status_code==200 and r2.json()["duplicate_count"]==1
    ah=admin_headers(client)
    alerts=client.get("/api/v1/alerts",headers=ah)
    assert alerts.status_code==200 and any(x["event_id"]==event["event_id"] for x in alerts.json()["items"])

def test_rejects_unauthenticated_events(client):
    r=client.post("/api/v1/activity/batch",json={"events":[]})
    assert r.status_code==401

def test_rejects_naive_timestamp(client):
    a=enroll(client)
    e={"event_id":"bad-"+uuid.uuid4().hex,"agent_id":a["agent_id"],"computer_id":"LAB-TEST-01","timestamp":"2026-11-16T09:30:00","event_type":"SYSTEM_ACTIVITY","metadata":{}}
    r=client.post("/api/v1/activity",headers={"Authorization":"Bearer "+a["token"]},json=e)
    assert r.status_code==422

def test_dashboard_requires_admin(client):
    assert client.get("/api/v1/dashboard/overview").status_code==401
    assert client.get("/api/v1/dashboard/overview",headers=admin_headers(client)).status_code==200


@pytest.mark.parametrize("event_type,metadata", [
    ("LOGIN_ACTIVITY", {"interval_counts":{"login_success":1,"login_failure":0}}),
    ("FILE_ACTIVITY", {"interval_counts":{"created":1,"modified":2,"deleted":0}}),
    ("USB_ACTIVITY", {"connected_count":0,"disconnected_count":0,"events":[]}),
    ("NETWORK_ACTIVITY", {"interval_upload_bytes":100,"interval_download_bytes":200}),
    ("SYSTEM_HEALTH", {"cpu_percent":10,"memory_percent":30}),
    ("SYSTEM_ACTIVITY", {"process_count":10,"application_category_counts":{"other":10}}),
])
def test_existing_agent_event_types_are_accepted(client,event_type,metadata):
    a=enroll(client)
    event={"event_id":"compat-"+uuid.uuid4().hex,"agent_id":a["agent_id"],"computer_id":"LAB-TEST-01",
           "timestamp":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
           "event_type":event_type,"metadata":metadata}
    r=client.post("/api/v1/activity/batch",headers={"Authorization":"Bearer "+a["token"]},json={"events":[event]})
    assert r.status_code==200, r.text
