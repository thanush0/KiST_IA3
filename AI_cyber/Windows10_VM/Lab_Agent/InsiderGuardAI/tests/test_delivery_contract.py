"""Lab agent <-> Central Server delivery contract (httpx.MockTransport; the real-server version is the E2E run)."""
import dataclasses, json, httpx, pytest
import agent as agent_mod
from communication.server_client import ServerClient
from events.event_schema import ActivityEvent

def client(handler, **kw):
    c = ServerClient("https://central.example", token="tok", **kw)
    c.client = httpx.Client(transport=httpx.MockTransport(handler), headers={"Accept": "application/json"}); return c

def evs(n=3): return [ActivityEvent(agent_id="AG_1", computer_id="h", event_type="SYSTEM_ACTIVITY").json_dict() for _ in range(n)]

def test_register_sends_enrollment_code_header_only_when_configured():
    seen = []
    def h(req): seen.append(req.headers.get("x-enrollment-code")); return httpx.Response(200, json={"agent_id": "AG_1", "token": "t"})
    client(h, enrollment_code="code-123").register("h", "Linux", "1.0.0"); client(h).register("h", "Linux", "1.0.0")
    assert seen == ["code-123", None]

@pytest.mark.parametrize("body,expect_all", [
    ({"acknowledged_event_ids": "ALL"}, True),                                # current server
    ({"accepted_event_ids": [], "duplicate_event_ids": "ALL"}, True),         # lost-ack retry: duplicates are delivered
    ({"accepted": True}, True),                                               # legacy: bare accepted flag
    ({"accepted_event_ids": []}, False),                                      # legacy server, nothing new: cannot assume
    ({"accepted": False}, False),
])
def test_ack_parsing(body, expect_all):
    es = evs()
    ids = [e["event_id"] for e in es]
    body = {k: (ids if v == "ALL" else v) for k, v in body.items()}
    got = client(lambda r: httpx.Response(200, json=body)).send_batch(es)
    assert (set(got) == set(ids)) is expect_all

def test_never_acknowledges_ids_that_were_not_sent():
    es = evs(1)
    got = client(lambda r: httpx.Response(200, json={"acknowledged_event_ids": [es[0]["event_id"], "forged-id"]})).send_batch(es)
    assert got == [es[0]["event_id"]]

# ---- agent-level behaviour
@pytest.fixture
def ag(tmp_path, monkeypatch):
    s = dataclasses.replace(agent_mod.settings, queue_path=tmp_path / "d" / "q.sqlite3", log_path=tmp_path / "l" / "a.log", agent_id="AG_1", agent_token="tok", batch_size=10)
    monkeypatch.setattr(agent_mod, "settings", s)
    a = agent_mod.Agent(); return a

def put(a, n, **kw):
    es = [ActivityEvent(agent_id="AG_1", computer_id="h", event_type="SYSTEM_ACTIVITY", **kw).json_dict() for _ in range(n)]
    for e in es: a.queue.enqueue(e)
    return es

def test_duplicate_response_drains_queue(ag):
    es = put(ag, 2); ids = [e["event_id"] for e in es]
    ag.client = client(lambda r: httpx.Response(200, json={"accepted": True, "accepted_event_ids": [], "duplicate_event_ids": ids, "acknowledged_event_ids": ids}))
    ag.deliver(); assert ag.queue.pending_count() == 0

def test_poison_event_is_quarantined_and_good_events_still_delivered(ag):
    es = put(ag, 3); bad = es[1]["event_id"]; delivered = []
    def h(req):
        evts = json.loads(req.content)["events"]
        if any(e["event_id"] == bad for e in evts): return httpx.Response(403, json={"detail": "Event computer_id does not match registered computer"})
        delivered.extend(e["event_id"] for e in evts); return httpx.Response(200, json={"acknowledged_event_ids": [e["event_id"] for e in evts]})
    ag.client = client(h); ag.deliver()
    assert sorted(delivered) == sorted(e["event_id"] for e in es if e["event_id"] != bad)
    assert ag.queue.pending_count() == 0 and ag.queue.rejected_count() == 1

def test_transient_errors_keep_events_pending(ag):
    put(ag, 2)
    for resp in (httpx.Response(503), httpx.Response(429), httpx.Response(401)):
        ag.client = client(lambda r, resp=resp: resp); ag.deliver()
        assert ag.queue.pending_count() == 2 and ag.queue.rejected_count() == 0
    def boom(r): raise httpx.ConnectError("down")
    ag.client = client(boom); ag.deliver(); assert ag.queue.pending_count() == 2     # offline: buffered, no loss

def test_offline_then_recovery_delivers_everything_in_order(ag):
    es = put(ag, 4)
    def boom(r): raise httpx.ConnectError("down")
    ag.client = client(boom); ag.deliver(); ag.deliver()
    got = []
    def ok(r):
        e = json.loads(r.content)["events"]; got.extend(x["event_id"] for x in e); return httpx.Response(200, json={"acknowledged_event_ids": [x["event_id"] for x in e]})
    ag.client = client(ok); ag.deliver()
    assert got == [e["event_id"] for e in es] and ag.queue.pending_count() == 0

def test_enrollment_retries_instead_of_crashing(tmp_path, monkeypatch):
    s = dataclasses.replace(agent_mod.settings, queue_path=tmp_path / "d" / "q.sqlite3", log_path=tmp_path / "l" / "a.log", agent_id="", agent_token="", enroll_retry_max_seconds=5)
    monkeypatch.setattr(agent_mod, "settings", s)
    a = agent_mod.Agent(); calls = []
    def h(req):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json={"agent_id": "AG_9", "token": "T9"})
    a.client = client(h); a.client.token = ""
    monkeypatch.setattr(a.stop_event, "wait", lambda t=None: False)       # do not actually sleep
    assert a._enroll_with_retry() is True and a.agent_id == "AG_9" and len(calls) == 3
    import stat; assert stat.S_IMODE(a.credentials_path.stat().st_mode) == 0o600

def test_no_collection_before_enrollment(tmp_path, monkeypatch):
    s = dataclasses.replace(agent_mod.settings, queue_path=tmp_path / "d" / "q.sqlite3", log_path=tmp_path / "l" / "a.log", agent_id="", agent_token="")
    monkeypatch.setattr(agent_mod, "settings", s)
    a = agent_mod.Agent(); a.collect_once(); assert a.queue.pending_count() == 0   # no events with a bogus agent_id

def test_events_pass_schema_validation_gate(ag):
    ag._enqueue(ActivityEvent(agent_id="AG_1", computer_id="h", event_type="SYSTEM_ACTIVITY")); assert ag.queue.pending_count() == 1
    with pytest.raises(Exception): ag.queue.enqueue(ActivityEvent.model_validate({"agent_id": "a", "computer_id": "c", "event_type": "X", "bogus": 1}))
