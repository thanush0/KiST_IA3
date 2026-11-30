"""End-to-end API tests: issue -> claim -> prove (real Groth16 proof) -> verify."""

import copy
from datetime import date, timedelta

import pytest

from .conftest import DEFAULT_ATTRS, FAKE_VAULT, issue, mail_token, prove


def make_request(verifier, schema, predicates, **extra):
    res = verifier.post(
        "/api/verifier/requests",
        json={
            "name": "Over 18 check",
            "schema_id": schema["id"],
            "predicates": predicates,
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["request"]


def present(client, holder, credential, request_id, overrides=None, mutate=None):
    """Runs the holder side of a presentation; returns the submit response."""
    challenge = client.post(f"/api/requests/{request_id}/challenge")
    assert challenge.status_code == 201, challenge.text
    challenge = challenge.json()
    tree = client.get(f"/api/issuers/{credential['issuer']['id']}/tree").json()
    result = prove(holder, credential, challenge, tree["leaves"], overrides)
    if not result["ok"]:
        return None, result
    body = {
        "challenge": challenge["challenge"],
        "proof": result["proof"],
        "public_signals": result["publicSignals"],
    }
    if mutate:
        mutate(body)
    return client.post(f"/api/requests/{request_id}/proofs", json=body), body


AGE_18 = [{"field": "date_of_birth", "op": "age_gte", "value": 18}]


def test_full_flow(issuer_setup, make_holder, make_merchant, client):
    issuer, issuer_info, schema = issuer_setup
    holder = make_holder()
    credential = issue(issuer, schema, holder)
    assert credential["status"] == "active" and credential["leaf_index"] == 0

    wallet = holder.client.get("/api/wallet/credentials").json()["credentials"]
    assert [c["id"] for c in wallet] == [credential["id"]]

    verifier = make_merchant("Bar Verifier")
    request = make_request(
        verifier,
        schema,
        [*AGE_18, {"field": "country", "op": "eq", "value": "IN"}],
    )
    assert request["conditions"] == [
        "Age (from Date of birth) is at least 18",
        'Country is "IN"',
    ]

    # anonymous client: presenting needs no account
    public = client.get(f"/api/requests/{request['id']}")
    assert public.status_code == 200 and public.json()["request"]["verifier"] == "Bar Verifier"

    res, body = present(client, holder, credential, request["id"])
    assert res.status_code == 201, res.text
    receipt = res.json()
    assert receipt["verified"] is True and receipt["receipt_code"].startswith("PP-")

    # public signals reveal nothing about the attributes
    assert "19900517" not in body["public_signals"]

    # replaying the same proof fails: the challenge is single use
    replay = client.post(f"/api/requests/{request['id']}/proofs", json=body)
    assert replay.status_code == 400

    detail = verifier.get(f"/api/verifier/requests/{request['id']}").json()
    assert detail["request"]["presentation_count"] == 1
    assert detail["presentations"][0]["receipt_code"] == receipt["receipt_code"]

    check = client.get(f"/api/receipts/{receipt['receipt_code']}")
    assert check.status_code == 200
    assert check.json()["request"]["issuer"] == issuer_info["name"]
    assert client.get("/api/receipts/PP-AAAA-AAAA-AAAA").status_code == 404

    stats = verifier.get("/api/dashboard").json()
    assert stats["verified_presentations"] == 1 and stats["verification_requests"] == 1


def test_predicate_not_satisfied_cannot_be_proven(issuer_setup, make_holder, make_merchant, client):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    minor_dob = (date.today() - timedelta(days=365 * 16)).isoformat()
    credential = issue(issuer, schema, holder, {**DEFAULT_ATTRS, "date_of_birth": minor_dob})
    request = make_request(make_merchant(), schema, AGE_18)

    res, result = present(client, holder, credential, request["id"])
    assert res is None and "Assert Failed" in result["error"]

    # lying about the attribute breaks the issuer signature instead
    res, result = present(
        client,
        holder,
        credential,
        request["id"],
        overrides={"attrs": ["19900101", *credential["attr_values"][1:]]},
    )
    assert res is None and "Assert Failed" in result["error"]


def test_tampered_or_mismatched_proofs_rejected(issuer_setup, make_holder, make_merchant, client):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential = issue(issuer, schema, holder)
    verifier = make_merchant()
    strict = make_request(verifier, schema, [{"field": "tier", "op": "gte", "value": 5}])
    lenient = make_request(verifier, schema, [{"field": "tier", "op": "gte", "value": 1}])

    # tier is 3: cannot satisfy the strict request honestly
    res, _ = present(client, holder, credential, strict["id"])
    assert res is None

    # a proof built with relaxed bounds is rejected: bounds are public signals
    res, _ = present(
        client, holder, credential, strict["id"], overrides={"lower": ["0", "0", "1", "0"]}
    )
    assert res.status_code == 400
    assert "does not match" in res.json()["detail"]

    # a valid proof for one request cannot be submitted to another
    challenge = client.post(f"/api/requests/{strict['id']}/challenge").json()
    res, body = present(client, holder, credential, lenient["id"])
    assert res.status_code == 201
    cross = client.post(
        f"/api/requests/{strict['id']}/proofs", json={**body, "challenge": challenge["challenge"]}
    )
    assert cross.status_code == 400

    # flipping a proof element invalidates it
    def corrupt(body):
        body["proof"] = copy.deepcopy(body["proof"])
        body["proof"]["pi_a"][0] = str(int(body["proof"]["pi_a"][0]) + 1)

    res, _ = present(client, holder, credential, lenient["id"], mutate=corrupt)
    assert res.status_code == 400 and res.json()["detail"] == "Proof is invalid"

    # changing a public signal (the nullifier) invalidates it too
    def swap_nullifier(body):
        body["public_signals"] = ["12345", *body["public_signals"][1:]]

    res, _ = present(client, holder, credential, lenient["id"], mutate=swap_nullifier)
    assert res.status_code == 400

    def garbage(body):
        body["public_signals"] = ["abc"] * 17

    res, _ = present(client, holder, credential, lenient["id"], mutate=garbage)
    assert res.status_code == 422


def test_credential_is_bound_to_holder_secret(issuer_setup, make_holder, make_merchant, client):
    issuer, _, schema = issuer_setup
    holder, thief = make_holder(), make_holder("Thief")
    credential = issue(issuer, schema, holder)
    request = make_request(make_merchant(), schema, [])
    # the thief has all credential data but not the holder secret
    res, result = present(client, thief, credential, request["id"])
    assert res is None and "Assert Failed" in result["error"]


def test_revocation(issuer_setup, make_holder, make_merchant, client):
    issuer, _, schema = issuer_setup
    alice, bob = make_holder("Alice"), make_holder("Bob")
    cred_a = issue(issuer, schema, alice)
    cred_b = issue(issuer, schema, bob)
    request = make_request(make_merchant(), schema, AGE_18)

    res, _ = present(client, alice, cred_a, request["id"])
    assert res.status_code == 201

    # grab a challenge + the registry before the revocation happens
    old_challenge = client.post(f"/api/requests/{request['id']}/challenge").json()
    old_leaves = client.get(f"/api/issuers/{cred_a['issuer']['id']}/tree").json()["leaves"]

    revoked = issuer.post(
        f"/api/issuer/credentials/{cred_a['id']}/revoke", json={"reason": "Reported lost"}
    )
    assert revoked.status_code == 200 and revoked.json()["credential"]["status"] == "revoked"
    again = issuer.post(f"/api/issuer/credentials/{cred_a['id']}/revoke", json={})
    assert again.status_code == 409

    tree = client.get(f"/api/issuers/{cred_a['issuer']['id']}/tree").json()
    assert tree["leaves"][0] == "0" and tree["leaves"][1] != "0"

    # against the current registry no proof exists
    res, result = present(client, alice, cred_a, request["id"])
    assert res is None and "Assert Failed" in result["error"]

    # a proof against the pre-revocation registry verifies but its root is stale
    stale = prove(alice, cred_a, old_challenge, old_leaves)
    assert stale["ok"]
    res = client.post(
        f"/api/requests/{request['id']}/proofs",
        json={
            "challenge": old_challenge["challenge"],
            "proof": stale["proof"],
            "public_signals": stale["publicSignals"],
        },
    )
    assert res.status_code == 400 and "outdated" in res.json()["detail"]

    # other holders are unaffected
    res, _ = present(client, bob, cred_b, request["id"])
    assert res.status_code == 201

    wallet = alice.client.get("/api/wallet/credentials").json()["credentials"]
    assert wallet[0]["status"] == "revoked" and wallet[0]["revocation_reason"] == "Reported lost"


def test_single_use_requests(issuer_setup, make_holder, make_merchant, client):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential = issue(issuer, schema, holder)
    verifier = make_merchant()
    once = make_request(verifier, schema, [], single_use=True)
    many = make_request(verifier, schema, [])

    first, body1 = present(client, holder, credential, once["id"])
    assert first.status_code == 201
    second, body2 = present(client, holder, credential, once["id"])
    assert second.status_code == 409
    assert body1["public_signals"][0] == body2["public_signals"][0]  # same nullifier

    # nullifiers are scoped per request: no cross-request linkability
    res, body3 = present(client, holder, credential, many["id"])
    assert res.status_code == 201
    assert body3["public_signals"][0] != body1["public_signals"][0]
    res, _ = present(client, holder, credential, many["id"])
    assert res.status_code == 201


def test_closed_and_expired(issuer_setup, make_holder, make_merchant, client):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    verifier = make_merchant()
    request = make_request(verifier, schema, [])
    closed = verifier.patch(f"/api/verifier/requests/{request['id']}", json={"active": False})
    assert closed.status_code == 200
    assert client.post(f"/api/requests/{request['id']}/challenge").status_code == 409

    past = issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": "r@example.com",
            "attributes": DEFAULT_ATTRS,
            "expires_on": "2020-01-01",
        },
    )
    assert past.status_code == 422

    # a credential cannot be proven after its expiry time
    open_request = make_request(verifier, schema, [])
    credential = issue(
        issuer, schema, holder, expires_on=(date.today() + timedelta(days=30)).isoformat()
    )
    assert credential["expires_at"] is not None
    res, result = present(
        client,
        holder,
        credential,
        open_request["id"],
        overrides={"currentTime": str(credential["expiry"] + 1)},
    )
    assert res is None and "Assert Failed" in result["error"]
    res, _ = present(client, holder, credential, open_request["id"])
    assert res.status_code == 201


def test_claim_rules(issuer_setup, make_holder, make_user):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    offer = issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": holder.client.email,
            "attributes": DEFAULT_ATTRS,
        },
    ).json()["credential"]
    assert offer["status"] == "offered"
    token = mail_token(holder.client.email, "issued you")

    # an unrelated account cannot use the token
    no_wallet = make_user()
    assert no_wallet.post("/api/wallet/offers/claim", json={"token": token}).status_code == 403

    assert holder.client.post("/api/wallet/offers/claim", json={"token": token}).status_code == 201
    # tokens are one-time
    other = make_holder()
    assert other.client.post("/api/wallet/offers/claim", json={"token": token}).status_code == 403
    assert (
        other.client.post("/api/wallet/offers/claim", json={"token": "x" * 43}).status_code == 404
    )
    # identity can only be set once
    again = holder.client.put(
        "/api/wallet/identity", json={"commitment": "123", "vault": FAKE_VAULT}
    )
    assert again.status_code == 409

    listed = issuer.get("/api/issuer/credentials").json()["credentials"][0]
    assert listed["status"] == "active" and "claim_code" not in listed
    assert listed["invitation"]["status"] == "claimed"


def test_authorization_boundaries(
    issuer_setup, make_holder, make_merchant, make_college, make_user, client
):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential = issue(issuer, schema, holder)
    verifier = make_merchant()
    request = make_request(verifier, schema, [])

    # unauthenticated
    for method, url in [
        ("GET", "/api/wallet/credentials"),
        ("GET", "/api/issuer"),
        ("GET", "/api/verifier/requests"),
        ("GET", "/api/schemas"),
        ("POST", "/api/issuer/credentials"),
    ]:
        assert client.request(method, url, json={}).status_code == 401, url

    # another college cannot see, revoke or issue against someone else's data
    rival = make_college(college_name="Rival College")
    assert rival.get("/api/issuer/credentials").json() == {"credentials": []}
    url = f"/api/issuer/credentials/{credential['id']}/revoke"
    assert rival.post(url, json={}).status_code == 404
    foreign = rival.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": "r@example.com",
            "attributes": DEFAULT_ATTRS,
        },
    )
    assert foreign.status_code == 404
    assert rival.delete(f"/api/issuer/schemas/{schema['id']}").status_code == 404

    # verifier requests are private to their owner
    other_merchant = make_merchant()
    assert other_merchant.get(f"/api/verifier/requests/{request['id']}").status_code == 404
    assert other_merchant.delete(f"/api/verifier/requests/{request['id']}").status_code == 404
    assert make_user().get("/api/wallet/credentials").json() == {"credentials": []}

    # issuer responses never expose key material
    profile = issuer.get("/api/issuer").json()["issuer"]
    assert "encrypted_private_key" not in profile and "privateKey" not in str(profile)
    assert profile["stats"] == {"offered": 0, "active": 1, "revoked": 0}


def test_schema_and_issuer_management(issuer_setup, make_merchant):
    user, _, _ = issuer_setup
    patched = user.patch("/api/issuer", json={"website": "https://o.rg", "description": "Hi"})
    assert patched.status_code == 200 and patched.json()["issuer"]["website"] == "https://o.rg"
    assert user.patch("/api/issuer", json={"website": "javascript:alert(1)"}).status_code == 422
    # the vetted college name cannot be changed
    original = user.get("/api/issuer").json()["issuer"]["name"]
    user.patch("/api/issuer", json={"name": "Renamed", "website": ""})
    assert user.get("/api/issuer").json()["issuer"]["name"] == original

    fields = [{"name": "tier", "type": "number"}]
    created = user.post("/api/issuer/schemas", json={"name": "Membership", "fields": fields})
    assert created.status_code == 201
    schema = created.json()["schema"]
    dup = user.post("/api/issuer/schemas", json={"name": "Membership", "fields": fields})
    assert dup.status_code == 409
    bad = user.post(
        "/api/issuer/schemas", json={"name": "Bad", "fields": [{"name": "X Y", "type": "number"}]}
    )
    assert bad.status_code == 422

    assert len(user.get("/api/schemas", params={"q": "member"}).json()["schemas"]) >= 1
    assert user.get("/api/schemas", params={"q": "%_nomatch"}).json()["schemas"] == []

    wrong_type = user.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": "r@example.com",
            "attributes": {"tier": "gold"},
        },
    )
    assert wrong_type.status_code == 422

    offer = user.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": "r@example.com",
            "attributes": {"tier": 2},
        },
    ).json()["credential"]
    assert user.delete(f"/api/issuer/schemas/{schema['id']}").status_code == 409
    assert user.delete(f"/api/issuer/credentials/{offer['id']}").status_code == 204
    assert user.delete(f"/api/issuer/schemas/{schema['id']}").status_code == 204

    merchant = make_merchant()
    gone = merchant.post(
        "/api/verifier/requests",
        json={"name": "Req", "schema_id": schema["id"], "predicates": []},
    )
    assert gone.status_code == 404  # schema is gone


@pytest.mark.parametrize("payload", ["' OR 1=1 --", "<script>alert(1)</script>"])
def test_hostile_strings_are_stored_inertly(make_user, make_college, payload):
    user = make_user(payload)
    assert user.get("/api/auth/me").json()["user"]["name"] == payload
    college = make_college(college_name=payload, admin_name=payload)
    assert college.get("/api/issuer").json()["issuer"]["name"] == payload
    assert college.get("/api/schemas", params={"q": payload}).status_code == 200
