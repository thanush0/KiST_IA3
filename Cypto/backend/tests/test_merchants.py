"""Phase 3: merchant profiles and approval, verification checks (nonce, expiry, audience),
real Groth16 presentations, eligibility results, history isolation and student privacy."""

import json
import os
import subprocess
import sys
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .conftest import (
    _BASE_URL,
    ADMIN_PASSWORD,
    ROOT,
    Client,
    issue,
    merchant_form,
    prove,
    register_merchant,
)

AGE_18 = [{"field": "date_of_birth", "op": "age_gte", "value": 18}]
UNDER_AGE = [{"field": "date_of_birth", "op": "age_gte", "value": 99}]


def db_exec(sql: str, **params):
    from app.db import new_session

    with new_session() as session:
        result = session.execute(text(sql), params)
        rows = result.all() if result.returns_rows else None
        session.commit()
        return rows


def make_rule(merchant: Client, schema: dict, predicates=None, **extra) -> dict:
    res = merchant.post(
        "/api/verifier/requests",
        json={
            "name": "Student discount",
            "schema_id": schema["id"],
            "predicates": AGE_18 if predicates is None else predicates,
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["request"]


def open_check(merchant: Client, rule: dict, **extra) -> dict:
    res = merchant.post("/api/verifier/checks", json={"request_id": rule["id"], **extra})
    assert res.status_code == 201, res.text
    return res.json()["check"]


def answer(client: Client, holder, credential: dict, check_id: str, overrides=None):
    """The wallet side: fetch the challenge, build a real proof, return the submit body."""
    got = client.get(f"/api/checks/{check_id}")
    assert got.status_code == 200, got.text
    challenge = got.json()["challenge"]
    assert challenge is not None
    tree = client.get(f"/api/issuers/{credential['issuer']['id']}/tree").json()
    result = prove(holder, credential, challenge, tree["leaves"], overrides)
    if not result["ok"]:
        return None, result
    return {
        "challenge": challenge["challenge"],
        "proof": result["proof"],
        "public_signals": result["publicSignals"],
    }, result


def submit(client: Client, check_id: str, body: dict):
    return client.post(f"/api/checks/{check_id}/proofs", json=body)


def assert_no_private_data(holder, *payloads) -> None:
    blob = json.dumps(payloads)
    for secret in (
        "1990-05-17",
        "19900517",
        '"IN"',
        holder.client.email,
        holder.secret,
        "Holder",
    ):
        assert secret not in blob, secret


@pytest.fixture
def setup(issuer_setup, make_holder, make_merchant):
    issuer, issuer_info, schema = issuer_setup
    holder = make_holder("Holder Alice")
    credential = issue(issuer, schema, holder)
    merchant = make_merchant("Campus Books")
    rule = make_rule(merchant, schema)
    return {
        "issuer": issuer,
        "schema": schema,
        "holder": holder,
        "credential": credential,
        "merchant": merchant,
        "rule": rule,
    }


# ---- registration and approval ---------------------------------------------------------


def test_merchant_registration_is_pending_and_untrusted(app, make_admin, issuer_setup):
    _, _, schema = issuer_setup
    merchant = register_merchant(app, business_name="Fresh Shop")
    profile = merchant.merchant
    assert merchant.user["role"] == "merchant"
    assert profile["status"] == "PENDING_VERIFICATION"
    assert profile["business_name"] == "Fresh Shop" and profile["owner"]["name"]
    assert profile["email"] == merchant.email  # business email defaults to the sign-in email

    # no trust yet: neither rules nor checks
    res = merchant.post(
        "/api/verifier/requests",
        json={"name": "Over 18", "schema_id": schema["id"], "predicates": AGE_18},
    )
    assert res.status_code == 403 and "approval" in res.json()["detail"]
    assert (
        merchant.post("/api/verifier/checks", json={"request_id": str(uuid.uuid4())}).status_code
        == 403
    )
    # a merchant can still read their own state
    assert merchant.get("/api/verifier/requests").status_code == 200
    assert merchant.get("/api/verifier/checks").json()["total"] == 0

    admin = make_admin()
    assert admin.post(f"/api/admin/merchants/{profile['id']}/approve").status_code == 200
    assert merchant.get("/api/merchants/me").json()["merchant"]["status"] == "APPROVED"
    assert (
        merchant.post(
            "/api/verifier/requests",
            json={"name": "Over 18", "schema_id": schema["id"], "predicates": AGE_18},
        ).status_code
        == 201
    )


def test_registration_validation_and_roles(app, client, make_user):
    ok = merchant_form()
    assert client.post("/api/merchants/register", json=ok).status_code == 201
    assert Client(app).post("/api/merchants/register", json=ok).status_code == 409  # same email
    bad = [
        {"website": "javascript:alert(1)"},
        {"website": "not a url"},
        {"category": "Weapons"},
        {"business_name": "x"},
        {"password": "short"},
        {"email": "nope"},
    ]
    for override in bad:
        res = Client(app).post("/api/merchants/register", json=merchant_form(**override))
        assert res.status_code == 422, override
    # the role cannot be chosen through the student registration endpoint
    res = Client(app).post(
        "/api/auth/register",
        json={"email": "x@example.com", "name": "X", "password": "y" * 12, "role": "merchant"},
    )
    assert res.status_code == 422
    # a student cannot use merchant endpoints; a merchant cannot use student ones
    student = make_user("Student")
    assert student.get("/api/merchants/me").status_code == 403
    assert student.get("/api/verifier/checks").status_code == 403
    merchant = register_merchant(app)
    assert merchant.get("/api/wallet/credentials").status_code == 403
    assert Client(app).get("/api/merchants/me").status_code == 401


def test_admin_review_workflow(app, make_admin, make_user):
    merchant = register_merchant(app, business_name="Review Me")
    mid = merchant.merchant["id"]
    admin = make_admin()
    listed = admin.get("/api/admin/merchants", params={"status": "PENDING_VERIFICATION"}).json()
    assert mid in [m["id"] for m in listed["merchants"]]
    assert admin.get("/api/admin/stats").json()["merchants_pending"] >= 1

    # only administrators; no self-approval
    assert merchant.post(f"/api/admin/merchants/{mid}/approve").status_code == 403
    assert make_user().get("/api/admin/merchants").status_code == 403
    assert admin.post(f"/api/admin/merchants/{mid}/reject", json={}).status_code == 422
    assert (
        admin.post(f"/api/admin/merchants/{mid}/suspend", json={"reason": "x"}).status_code == 409
    )
    rejected = admin.post(f"/api/admin/merchants/{mid}/reject", json={"reason": "Not a business"})
    assert rejected.status_code == 200 and rejected.json()["merchant"]["status"] == "REJECTED"
    mine = merchant.get("/api/merchants/me").json()["merchant"]
    assert mine["status"] == "REJECTED" and mine["status_reason"] == "Not a business"
    assert admin.post(f"/api/admin/merchants/{mid}/approve").status_code == 409  # not revivable
    assert admin.post(f"/api/admin/merchants/{uuid.uuid4()}/approve").status_code == 404

    log = admin.get("/api/admin/audit-log").json()["entries"]
    assert any(e["action"] == "merchant.reject" and e["target_id"] == mid for e in log)
    summary = admin.get("/api/admin/merchants").json()["merchants"][0]
    assert "checks" in summary and "nullifier" not in json.dumps(summary)


def test_suspension_stops_checks_and_rules(setup, client):
    merchant, rule = setup["merchant"], setup["rule"]
    check = open_check(merchant, rule)
    mid = merchant.merchant["id"]
    admin = _admin_for(merchant)
    assert (
        admin.post(f"/api/admin/merchants/{mid}/suspend", json={"reason": "Complaints"}).status_code
        == 200
    )

    got = client.get(f"/api/checks/{check['id']}").json()
    assert got["challenge"] is None  # nothing left to answer
    assert merchant.post("/api/verifier/checks", json={"request_id": rule["id"]}).status_code == 403
    assert client.post(f"/api/requests/{rule['id']}/challenge").status_code == 409
    # cancelling stays possible: it only reduces risk
    assert merchant.post(f"/api/verifier/checks/{check['id']}/cancel").status_code == 200
    reactivated = admin.post(f"/api/admin/merchants/{mid}/reactivate")
    assert reactivated.status_code == 200
    assert merchant.post("/api/verifier/checks", json={"request_id": rule["id"]}).status_code == 201


def _admin_for(merchant: Client) -> Client:
    admin = Client(merchant.http.app)
    email = db_exec("select email from users where role = 'admin' limit 1")[0][0]
    res = admin.post("/api/auth/login", json={"email": email, "password": ADMIN_PASSWORD})
    assert res.status_code == 200, res.text
    admin.csrf = res.json()["csrf_token"]
    return admin


# ---- profile ----------------------------------------------------------------------------


def test_profile_update_limits(app, setup):
    merchant = setup["merchant"]
    before = merchant.get("/api/merchants/me").json()["merchant"]
    res = merchant.patch(
        "/api/merchants/me",
        json={
            "description": "  New   description ",
            "category": "Software",
            "website": "https://new.example.org",
            "student_discount_percent": 25,
            # identity fields are fixed once reviewed; extra keys are ignored, never applied
            "business_name": "Evil Rename",
            "email": "evil@example.com",
            "status": "APPROVED",
        },
    )
    assert res.status_code == 200, res.text
    now = res.json()["merchant"]
    assert now["description"] == "New description" and now["category"] == "Software"
    assert now["student_discount_percent"] == 25
    assert now["business_name"] == before["business_name"] and now["email"] == before["email"]

    for bad in (
        {"website": "ftp://x.example.com"},
        {"student_discount_percent": 0},
        {"student_discount_percent": 95},
        {"category": "Other\nX"},
    ):
        assert merchant.patch("/api/merchants/me", json=bad).status_code == 422, bad

    assert (
        merchant.patch("/api/merchants/me", json={"shop_rule_id": setup["rule"]["id"]}).json()[
            "merchant"
        ]["shop_rule_id"]
        == setup["rule"]["id"]
    )
    # clearing works, and someone else's rule cannot be attached
    assert (
        merchant.patch("/api/merchants/me", json={"shop_rule_id": None}).json()["merchant"][
            "shop_rule_id"
        ]
        is None
    )
    other = _approved(app)
    assert (
        other.patch("/api/merchants/me", json={"shop_rule_id": setup["rule"]["id"]}).status_code
        == 404
    )


def _approved(app) -> Client:
    merchant = register_merchant(app)
    admin = _admin_for(merchant)
    assert admin.post(f"/api/admin/merchants/{merchant.merchant['id']}/approve").status_code == 200
    return merchant


def test_cross_merchant_isolation(app, setup, client):
    a, rule = setup["merchant"], setup["rule"]
    b = _approved(app)
    check = open_check(a, rule)

    assert b.get(f"/api/verifier/checks/{check['id']}").status_code == 404
    assert b.post(f"/api/verifier/checks/{check['id']}/cancel").status_code == 404
    assert b.get(f"/api/verifier/requests/{rule['id']}").status_code == 404
    assert b.post("/api/verifier/checks", json={"request_id": rule["id"]}).status_code == 404
    assert (
        b.patch(f"/api/verifier/requests/{rule['id']}", json={"active": False}).status_code == 404
    )
    assert b.get("/api/verifier/checks").json() == {"checks": [], "total": 0}
    assert check["id"] in [c["id"] for c in a.get("/api/verifier/checks").json()["checks"]]
    # nothing changed for the owner
    assert a.get(f"/api/verifier/checks/{check['id']}").json()["check"]["status"] == "PENDING"
    # anonymous callers cannot use the merchant API at all
    assert client.get(f"/api/verifier/checks/{check['id']}").status_code == 401


# ---- creating checks --------------------------------------------------------------------


def test_check_creation_is_server_controlled(setup, client):
    merchant, rule = setup["merchant"], setup["rule"]
    res = merchant.post(
        "/api/verifier/checks",
        json={"request_id": rule["id"], "reference": "order-1001", "ttl_seconds": 120},
    )
    body = res.json()
    assert res.status_code == 201
    check = body["check"]
    assert body["verify_url"].endswith(f"/check/{check['id']}")
    assert check["status"] == "PENDING" and check["eligibility"] is None
    assert check["reference"] == "order-1001"
    assert "nonce" not in json.dumps(body) and "challenge" not in json.dumps(body)

    # the nonce is random per check and never repeats
    nonces = {
        client.get(f"/api/checks/{open_check(merchant, rule)['id']}").json()["challenge"][
            "challenge"
        ]
        for _ in range(6)
    }
    assert len(nonces) == 6 and all(int(n) > 2**100 for n in nonces)

    # expiry is chosen within server limits; the browser cannot widen them
    from app.config import get_settings

    cap = get_settings().check_max_ttl_seconds
    for ttl, ok in ((59, False), (86401, False), (cap + 500, True)):
        res = merchant.post(
            "/api/verifier/checks", json={"request_id": rule["id"], "ttl_seconds": ttl}
        )
        assert (res.status_code == 201) is ok, ttl
    long = merchant.post(
        "/api/verifier/checks", json={"request_id": rule["id"], "ttl_seconds": cap + 500}
    ).json()["check"]
    rows = db_exec(
        "select extract(epoch from expires_at - created_at) from verification_checks "
        "where id = cast(:i as uuid)",
        i=long["id"],
    )
    assert round(float(rows[0][0])) == cap

    for bad in (
        {"reference": "has space"},
        {"reference": "x" * 65},
        {"request_id": "not-a-uuid"},
    ):
        res = merchant.post("/api/verifier/checks", json={"request_id": rule["id"], **bad})
        assert res.status_code == 422, bad
    assert (
        merchant.post("/api/verifier/checks", json={"request_id": str(uuid.uuid4())}).status_code
        == 404
    )

    # a disabled rule creates no new checks
    merchant.patch(f"/api/verifier/requests/{rule['id']}", json={"active": False})
    assert merchant.post("/api/verifier/checks", json={"request_id": rule["id"]}).status_code == 409


def test_open_check_cap(setup):
    from app.config import get_settings

    settings = get_settings()
    original = settings.max_open_checks_per_merchant
    settings.max_open_checks_per_merchant = 2
    try:
        merchant, rule = setup["merchant"], setup["rule"]
        first = open_check(merchant, rule)
        open_check(merchant, rule)
        assert (
            merchant.post("/api/verifier/checks", json={"request_id": rule["id"]}).status_code
            == 429
        )
        merchant.post(f"/api/verifier/checks/{first['id']}/cancel")
        assert open_check(merchant, rule)["status"] == "PENDING"
    finally:
        settings.max_open_checks_per_merchant = original


def test_check_rate_limit_rules(monkeypatch):
    from app.ratelimit import RateLimiter

    monkeypatch.setattr("app.ratelimit.time.time", lambda: 1_700_000_010)  # fixed window
    limiter = RateLimiter()
    hits = [limiter.check("1.2.3.4", "POST", "/api/verifier/checks") for _ in range(61)]
    assert hits[:60] == [None] * 60 and hits[60] is not None
    proofs = [
        limiter.check("5.6.7.8", "POST", f"/api/checks/{uuid.uuid4()}/proofs") for _ in range(41)
    ]
    assert proofs[40] is not None and proofs[39] is None


# ---- the proof flow ---------------------------------------------------------------------


def test_valid_proof_is_eligible_and_leaks_nothing(setup, client):
    merchant, rule, holder, credential = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
    )
    check = open_check(merchant, rule, reference="order-7")
    public = client.get(f"/api/checks/{check['id']}").json()
    assert public["check"]["merchant"]["name"] == "Campus Books"
    assert public["check"]["rule"]["conditions"] == ["Age (from Date of birth) is at least 18"]
    assert public["check"]["eligibility"] is None

    body, _ = answer(client, holder, credential, check["id"])
    res = submit(client, check["id"], body)
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["result"] == "ELIGIBLE" and out["check"]["eligibility"] == "ELIGIBLE"
    assert out["receipt_code"].startswith("PP-")

    seen = merchant.get(f"/api/verifier/checks/{check['id']}").json()["check"]
    assert seen["status"] == "ELIGIBLE" and seen["eligibility"] == "ELIGIBLE"
    assert seen["reason"] is None and seen["reference"] == "order-7" and seen["completed_at"]
    # the merchant sees an outcome and timing: no more keys than these
    assert set(seen) == {
        "id", "rule", "reference", "status", "eligibility", "reason", "reason_label",
        "attempts", "created_at", "expires_at", "completed_at",
    }  # fmt: skip
    history = merchant.get("/api/verifier/checks").json()
    assert_no_private_data(holder, public, out, seen, history, body["public_signals"])

    # replays learn nothing: the same proof, and a fresh answer to the same check
    again = submit(client, check["id"], body)
    assert again.status_code == 409 and again.json()["detail"] == (
        "This verification request is no longer open"
    )
    assert client.post(f"/api/checks/{check['id']}/decline", json={}).status_code == 409
    after = client.get(f"/api/checks/{check['id']}").json()
    assert after["challenge"] is None and after["check"]["eligibility"] == "ELIGIBLE"
    assert (
        merchant.get(f"/api/verifier/checks/{check['id']}").json()["check"]["status"] == "ELIGIBLE"
    )


def test_invalid_proof_and_tampered_inputs_are_not_eligible(setup, client):
    merchant, rule, holder, credential = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
    )
    first, second, third = (open_check(merchant, rule) for _ in range(3))
    body, _ = answer(client, holder, credential, first["id"])

    # 1. a corrupted proof
    broken = json.loads(json.dumps(body))
    broken["proof"]["pi_a"][0] = str((int(broken["proof"]["pi_a"][0]) + 1) % (2**254))
    res = submit(client, first["id"], broken)
    assert res.status_code == 200
    assert res.json()["result"] == "NOT_ELIGIBLE" and res.json()["reason"] == "invalid_proof"
    assert res.json()["retry"] is False
    seen = merchant.get(f"/api/verifier/checks/{first['id']}").json()["check"]
    assert seen["eligibility"] == "NOT_ELIGIBLE" and seen["reason"] == "invalid_proof"
    assert seen["reason_label"] and submit(client, first["id"], body).status_code == 409

    # 2. a valid proof with a modified public input (here: the claim bound)
    body2, _ = answer(client, holder, credential, second["id"])
    tampered = json.loads(json.dumps(body2))
    # upper bound of attribute 0 (the age cut-off date): loosened by one day
    tampered["public_signals"][11] = str(int(tampered["public_signals"][11]) + 86400)
    res = submit(client, second["id"], tampered)
    assert res.json()["result"] == "NOT_ELIGIBLE" and res.json()["reason"] == "mismatch"

    # 3. a proof is bound to one check: answering another check with it fails
    body3, _ = answer(client, holder, credential, third["id"])
    other = open_check(merchant, rule)
    res = submit(client, other["id"], body3)
    assert res.json()["result"] == "NOT_ELIGIBLE" and res.json()["reason"] == "mismatch"
    # ...and the check it was built for is untouched and can still be answered
    assert submit(client, third["id"], body3).json()["result"] == "ELIGIBLE"

    # malformed payloads are rejected before touching the check
    pending = open_check(merchant, rule)
    junk = json.loads(json.dumps(body3))
    junk["public_signals"][0] = "abc"
    assert submit(client, pending["id"], junk).status_code == 422
    assert merchant.get(f"/api/verifier/checks/{pending['id']}").json()["check"]["attempts"] == 0
    assert client.post(f"/api/checks/{pending['id']}/proofs", json={}).status_code == 422
    assert client.get(f"/api/checks/{uuid.uuid4()}").status_code == 404


def test_wrong_merchant_audience_cannot_reuse_a_proof(app, setup, client):
    merchant_a, rule_a, holder, credential = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
    )
    merchant_b = _approved(app)
    rule_b = make_rule(merchant_b, setup["schema"])
    check_a, check_b = open_check(merchant_a, rule_a), open_check(merchant_b, rule_b)
    body_a, _ = answer(client, holder, credential, check_a["id"])

    # merchant B tries to use a proof the student made for merchant A
    res = submit(client, check_b["id"], body_a)
    assert res.json()["result"] == "NOT_ELIGIBLE" and res.json()["reason"] == "mismatch"
    assert (
        merchant_b.get(f"/api/verifier/checks/{check_b['id']}").json()["check"]["eligibility"]
        == "NOT_ELIGIBLE"
    )
    # merchant A's result is its own
    assert submit(client, check_a["id"], body_a).json()["result"] == "ELIGIBLE"
    assert merchant_b.get("/api/verifier/checks").json()["total"] == 1


def test_single_use_rule_blocks_second_discount(setup, client, issuer_setup):
    merchant, schema, holder, credential = (
        setup["merchant"],
        setup["schema"],
        setup["holder"],
        setup["credential"],
    )
    rule = make_rule(merchant, schema, single_use=True)
    first, second = open_check(merchant, rule), open_check(merchant, rule)
    body, _ = answer(client, holder, credential, first["id"])
    assert submit(client, first["id"], body).json()["result"] == "ELIGIBLE"
    body2, _ = answer(client, holder, credential, second["id"])
    res = submit(client, second["id"], body2).json()
    assert res["result"] == "NOT_ELIGIBLE" and res["reason"] == "already_used"


def test_expiry_cancellation_and_disabled_rule(setup, client):
    merchant, rule, holder, credential = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
    )
    # expired check: no challenge, no proof, generic reason
    old = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, old["id"])
    db_exec(
        "update verification_checks set expires_at = now() - interval '1 second' "
        "where id = cast(:i as uuid)",
        i=old["id"],
    )
    got = client.get(f"/api/checks/{old['id']}").json()
    assert got["challenge"] is None and got["check"]["status"] == "EXPIRED"
    assert (
        got["check"]["eligibility"] == "NOT_ELIGIBLE"
        and got["check"]["reason"] == "request_expired"
    )
    assert submit(client, old["id"], body).status_code == 409
    seen = merchant.get(f"/api/verifier/checks/{old['id']}").json()["check"]
    assert seen["status"] == "EXPIRED" and seen["eligibility"] == "NOT_ELIGIBLE"
    assert merchant.post(f"/api/verifier/checks/{old['id']}/cancel").status_code == 409

    # cancelled check
    cancelled = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, cancelled["id"])
    res = merchant.post(f"/api/verifier/checks/{cancelled['id']}/cancel")
    assert res.status_code == 200 and res.json()["check"]["status"] == "CANCELLED"
    assert res.json()["check"]["eligibility"] == "NOT_ELIGIBLE"
    assert submit(client, cancelled["id"], body).status_code == 409
    assert merchant.post(f"/api/verifier/checks/{cancelled['id']}/cancel").status_code == 409
    assert client.get(f"/api/checks/{cancelled['id']}").json()["challenge"] is None

    # a finished check cannot be cancelled into something else
    done = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, done["id"])
    assert submit(client, done["id"], body).json()["result"] == "ELIGIBLE"
    assert merchant.post(f"/api/verifier/checks/{done['id']}/cancel").status_code == 409
    assert (
        merchant.get(f"/api/verifier/checks/{done['id']}").json()["check"]["status"] == "ELIGIBLE"
    )

    # disabling the rule closes its open checks to new answers
    live = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, live["id"])
    merchant.patch(f"/api/verifier/requests/{rule['id']}", json={"active": False})
    assert submit(client, live["id"], body).status_code == 409
    # deleting a rule cancels its open checks and keeps the history row
    rule2 = make_rule(merchant, setup["schema"])
    pending = open_check(merchant, rule2)
    assert merchant.delete(f"/api/verifier/requests/{rule2['id']}").status_code == 204
    seen = merchant.get(f"/api/verifier/checks/{pending['id']}").json()["check"]
    assert seen["status"] == "CANCELLED" and seen["rule"]["name"] == "Student discount"
    assert seen["rule"]["id"] is None


def test_credential_expiry_is_enforced_by_the_circuit(
    issuer_setup, make_holder, make_merchant, client
):
    from datetime import date, timedelta

    issuer, _, schema = issuer_setup
    holder = make_holder("Expiring")
    credential = issue(
        issuer, schema, holder, expires_on=(date.today() + timedelta(days=2)).isoformat()
    )
    merchant = make_merchant("Expiry Shop")
    rule = make_rule(merchant, schema)

    # server time is fixed at check creation; a time after the expiry cannot be proven
    late = open_check(merchant, rule)
    db_exec(
        "update verification_checks set issued_time = :t where id = cast(:i as uuid)",
        t=credential["expiry"] + 1,
        i=late["id"],
    )
    body, result = answer(client, holder, credential, late["id"])
    assert body is None and "Assert Failed" in result["error"]
    # the wallet reports it; only a denial can come out of that
    res = client.post(f"/api/checks/{late['id']}/decline", json={"reason": "credential_expired"})
    assert res.json()["check"]["reason"] == "credential_expired"

    # a client cannot move the time: a proof for another time does not match the check
    fresh = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, fresh["id"], overrides={"currentTime": "1000"})
    res = submit(client, fresh["id"], body).json()
    assert res["result"] == "NOT_ELIGIBLE" and res["reason"] == "mismatch"

    # and an unexpired credential passes
    ok = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, ok["id"])
    assert submit(client, ok["id"], body).json()["result"] == "ELIGIBLE"


def test_revoked_credential_is_not_eligible(setup, client):
    merchant, rule, holder, credential, issuer = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
        setup["issuer"],
    )
    check = open_check(merchant, rule)
    stale_body, _ = answer(client, holder, credential, check["id"])  # built before revocation
    again = open_check(merchant, rule)
    stale_again, _ = answer(client, holder, credential, again["id"])
    assert (
        issuer.post(
            f"/api/issuer/credentials/{credential['id']}/revoke", json={"reason": "Lost"}
        ).status_code
        == 200
    )

    # the old proof verifies cryptographically but its registry root is retired
    res = submit(client, check["id"], stale_body).json()
    assert res["result"] == "NOT_ELIGIBLE" and res["reason"] == "outdated_registry"
    assert res["retry"] is True  # registry changes are retryable, a few times
    assert (
        merchant.get(f"/api/verifier/checks/{check['id']}").json()["check"]["status"] == "PENDING"
    )

    # against the current registry no proof exists for a revoked credential
    body, result = answer(client, holder, credential, check["id"])
    assert body is None and "Assert Failed" in result["error"]
    declined = client.post(
        f"/api/checks/{check['id']}/decline", json={"reason": "credential_revoked"}
    )
    assert declined.json()["check"]["eligibility"] == "NOT_ELIGIBLE"
    seen = merchant.get(f"/api/verifier/checks/{check['id']}").json()["check"]
    assert seen["reason"] == "credential_revoked" and seen["attempts"] == 1

    # repeated stale proofs eventually end the check (retries are bounded)
    retries = [submit(client, again["id"], stale_again).json()["retry"] for _ in range(3)]
    assert retries == [True, True, False]
    final = merchant.get(f"/api/verifier/checks/{again['id']}").json()["check"]
    assert final["eligibility"] == "NOT_ELIGIBLE" and final["reason"] == "outdated_registry"
    assert submit(client, again["id"], stale_again).status_code == 409


def test_not_eligible_when_conditions_cannot_be_met(setup, client):
    merchant, schema, holder, credential = (
        setup["merchant"],
        setup["schema"],
        setup["holder"],
        setup["credential"],
    )
    strict = make_rule(merchant, schema, UNDER_AGE)
    check = open_check(merchant, strict)
    body, result = answer(client, holder, credential, check["id"])
    assert body is None and "Assert Failed" in result["error"]  # no proof can exist
    # nothing was granted by trying: still pending until the wallet declines or it expires
    assert (
        merchant.get(f"/api/verifier/checks/{check['id']}").json()["check"]["eligibility"] is None
    )
    res = client.post(f"/api/checks/{check['id']}/decline", json={"reason": "conditions_not_met"})
    seen = merchant.get(f"/api/verifier/checks/{check['id']}").json()["check"]
    assert res.status_code == 200 and seen["eligibility"] == "NOT_ELIGIBLE"
    assert seen["reason"] == "conditions_not_met"
    # an unknown reason cannot be injected
    other = open_check(merchant, strict)
    assert (
        client.post(f"/api/checks/{other['id']}/decline", json={"reason": "<b>x</b>"}).status_code
        == 422
    )
    assert (
        client.post(f"/api/checks/{other['id']}/decline", json={}).json()["check"]["reason"]
        == "declined"
    )


# ---- history ----------------------------------------------------------------------------


def test_history_filters_and_isolation(app, setup, client):
    merchant, rule, holder, credential = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
    )
    eligible = open_check(merchant, rule)
    body, _ = answer(client, holder, credential, eligible["id"])
    submit(client, eligible["id"], body)
    declined = open_check(merchant, rule)
    client.post(f"/api/checks/{declined['id']}/decline", json={})
    cancelled = open_check(merchant, rule)
    merchant.post(f"/api/verifier/checks/{cancelled['id']}/cancel")
    expired = open_check(merchant, rule)
    db_exec(
        "update verification_checks set expires_at = now() - interval '1 minute' "
        "where id = cast(:i as uuid)",
        i=expired["id"],
    )
    pending = open_check(merchant, rule)

    def ids(**params):
        res = merchant.get("/api/verifier/checks", params=params)
        assert res.status_code == 200, res.text
        return {c["id"] for c in res.json()["checks"]}

    assert ids() == {eligible["id"], declined["id"], cancelled["id"], expired["id"], pending["id"]}
    assert ids(status="ELIGIBLE") == {eligible["id"]}
    assert ids(status="NOT_ELIGIBLE") == {declined["id"]}
    assert ids(status="CANCELLED") == {cancelled["id"]}
    assert ids(status="EXPIRED") == {expired["id"]}
    assert ids(status="PENDING") == {pending["id"]}
    page = merchant.get("/api/verifier/checks", params={"limit": 2, "offset": 1}).json()
    assert len(page["checks"]) == 2 and page["total"] == 5
    assert merchant.get("/api/verifier/checks", params={"status": "bogus"}).status_code == 422
    assert merchant.get("/api/verifier/checks", params={"limit": 500}).status_code == 422

    # another merchant sees none of it, and the stored rows hold no student data
    other = _approved(app)
    assert other.get("/api/verifier/checks").json()["total"] == 0
    columns = {
        r[0]
        for r in db_exec(
            "select column_name from information_schema.columns "
            "where table_name = 'verification_checks'"
        )
    }
    assert not columns & {"user_id", "holder_id", "attributes", "name", "email", "proof"}


# ---- simulated shop ---------------------------------------------------------------------


def test_shop_flow_and_limits(app, setup, client, make_user):
    merchant, rule, holder, credential = (
        setup["merchant"],
        setup["rule"],
        setup["holder"],
        setup["credential"],
    )
    mid = merchant.merchant["id"]
    # no rule configured yet: shop exists, but offers no discount
    info = client.get(f"/api/shops/{mid}").json()["shop"]
    assert info["name"] == "Campus Books" and info["discount_available"] is False
    assert holder.client.post(f"/api/shops/{mid}/checks").status_code == 409

    merchant.patch(
        "/api/merchants/me", json={"shop_rule_id": rule["id"], "student_discount_percent": 20}
    )
    info = client.get(f"/api/shops/{mid}").json()["shop"]
    assert info["discount_available"] is True and info["discount_percent"] == 20
    assert info["claim"]["conditions"] == ["Age (from Date of birth) is at least 18"]
    assert "scope" not in json.dumps(info) and "schema_hash" not in json.dumps(info)

    # only a signed-in student can start a check; the browser sends no parameters
    assert client.post(f"/api/shops/{mid}/checks").status_code == 401
    assert merchant.post(f"/api/shops/{mid}/checks").status_code == 403
    sneaky = holder.client.post(
        f"/api/shops/{mid}/checks",
        json={"request_id": str(uuid.uuid4()), "eligible": True, "ttl_seconds": 99999},
    )
    assert sneaky.status_code == 201
    check_id = sneaky.json()["check_id"]

    body, _ = answer(holder.client, holder, credential, check_id)
    out = submit(client, check_id, body).json()
    assert out["result"] == "ELIGIBLE"
    seen = merchant.get(f"/api/verifier/checks/{check_id}").json()["check"]
    assert seen["eligibility"] == "ELIGIBLE" and seen["reference"] == "demo-shop"
    # nothing links the check to the student account
    assert holder.client.user["id"] not in json.dumps(seen)

    # not-approved merchants have no shop; unknown ids look the same
    pending = register_merchant(app)
    assert client.get(f"/api/shops/{pending.merchant['id']}").status_code == 404
    assert client.get(f"/api/shops/{uuid.uuid4()}").status_code == 404
    assert holder.client.post(f"/api/shops/{pending.merchant['id']}/checks").status_code == 404

    # the demo endpoint can be switched off (it is off by default in production)
    from app.config import get_settings

    settings = get_settings()
    settings.demo_shop_enabled = False
    try:
        assert client.get(f"/api/shops/{mid}").status_code == 404
        assert holder.client.post(f"/api/shops/{mid}/checks").status_code == 404
    finally:
        settings.demo_shop_enabled = True


def test_demo_shop_defaults(monkeypatch):
    from app.config import Settings

    base = {"secret_key": "k" * 32, "database_url": "postgresql+psycopg://x/y"}
    dev = Settings(**base, environment="development", mail_backend="console")
    assert dev.demo_shop_enabled is True
    prod = Settings(**base, environment="production", mail_backend="smtp")
    assert prod.demo_shop_enabled is False
    on = Settings(**base, environment="production", mail_backend="smtp", demo_shop_enabled=True)
    assert on.demo_shop_enabled is True


# ---- legacy behaviour kept --------------------------------------------------------------


def test_reusable_requests_still_work_for_approved_merchants_only(setup, client):
    merchant, rule = setup["merchant"], setup["rule"]
    public = client.get(f"/api/requests/{rule['id']}").json()["request"]
    assert public["verifier"] == "Campus Books"  # the business name, not the owner's name
    assert client.post(f"/api/requests/{rule['id']}/challenge").status_code == 201
    admin = _admin_for(merchant)
    admin.post(f"/api/admin/merchants/{merchant.merchant['id']}/suspend", json={"reason": "x"})
    assert client.post(f"/api/requests/{rule['id']}/challenge").status_code == 409


# ---- migration ---------------------------------------------------------------------------


def test_migration_0004_backfills_merchants_and_downgrades():
    """Runs 0003 -> 0004 -> 0003 on a scratch database holding a legacy merchant."""
    name = f"proofpass_mig_{uuid.uuid4().hex[:10]}"
    admin = create_engine(_BASE_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = make_url(_BASE_URL.render_as_string(hide_password=False)).set(database=name)
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)}

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(ROOT / "database/alembic.ini"), *args],
            check=True,
            cwd=ROOT / "backend",
            env=env,
            capture_output=True,
        )

    try:
        alembic("upgrade", "0003")
        engine = create_engine(url)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "insert into users (id, role, email, name, password_hash, created_at) values "
                    "(gen_random_uuid(), 'merchant', 'old@example.com', 'Old Merchant', 'x', "
                    "now()),"
                    "(gen_random_uuid(), 'student', 'stu@example.com', 'Student', 'x', now())"
                )
            )
        alembic("upgrade", "0004")
        with engine.connect() as conn:
            rows = conn.execute(
                text("select business_name, email, status from merchant_profiles")
            ).all()
        # only the merchant, never trusted by migration
        assert rows == [("Old Merchant", "old@example.com", "PENDING_VERIFICATION")]
        alembic("downgrade", "0003")
        with engine.connect() as conn:
            tables = {
                r[0]
                for r in conn.execute(
                    text(
                        "select table_name from information_schema.tables "
                        "where table_schema = 'public'"
                    )
                )
            }
            users = conn.execute(text("select count(*) from users")).scalar()
        assert "merchant_profiles" not in tables and "verification_checks" not in tables
        assert users == 2  # no accounts were touched
        engine.dispose()
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
