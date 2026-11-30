"""Phase 2: hashed claim invitations, email verification, CSV issuance, mailer."""

import hashlib
import logging
import secrets
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import text

from .conftest import (
    DEFAULT_ATTRS,
    Client,
    Holder,
    ensure_approved_student_domain,
    mail_token,
    verify_email,
)

ATTR_COLUMNS = "date_of_birth,country,tier,verified"
ATTR_ROW = "1990-05-17,IN,3,true"


# ---- helpers ----


def db_exec(sql: str, **params):
    from app.db import new_session

    with new_session() as session:
        result = session.execute(text(sql), params)
        rows = result.all() if result.returns_rows else None
        session.commit()
        return rows


def invite(issuer: Client, schema: dict, email: str, **extra):
    res = issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": email,
            "attributes": DEFAULT_ATTRS,
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["credential"], mail_token(email.strip().lower(), "issued you")


def claim(client: Client, token: str):
    return client.post("/api/wallet/offers/claim", json={"token": token})


def register_student(app, email: str | None = None) -> Client:
    """A newly registered student, intentionally left unverified and signed out."""
    ensure_approved_student_domain(app)
    client = Client(app)
    client.email = (email or f"{uuid.uuid4().hex[:12]}@example.com").strip().lower()
    client.password = "a-long-password-1"
    res = client.post(
        "/api/auth/register",
        json={"email": client.email, "name": "Student", "password": client.password},
    )
    assert res.status_code == 201, res.text
    assert client.http.cookies.get("pp_session") is None
    client.user = {"email": client.email, "email_verified": False}
    return client


def events(invitation_id: str) -> list[str]:
    rows = db_exec(
        "select event_type from claim_events where invitation_id = cast(:i as uuid) "
        "order by created_at",
        i=invitation_id,
    )
    return [r[0] for r in rows]


def csv_upload(issuer: Client, schema: dict, content: bytes | str, **extra):
    if isinstance(content, str):
        content = content.encode()
    return issuer.post(
        "/api/issuer/credentials/bulk",
        data={"schema_id": schema["id"], **extra},
        files={"file": ("students.csv", content, "text/csv")},
    )


def bulk_csv(*rows: str, header: str = f"email,name,{ATTR_COLUMNS}") -> str:
    return "\n".join([header, *rows]) + "\n"


# ---- invitation creation and storage ----


def test_issuing_creates_an_invitation_and_emails_the_student(issuer_setup, make_holder):
    from app.mailer import get_mailer

    issuer, info, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)

    inv = credential["invitation"]
    assert inv["status"] == "pending" and inv["delivery_status"] == "sent"
    assert inv["invited_email"] == holder.client.email
    assert set(inv) == {
        "id", "status", "invited_email", "expires_at", "created_at",
        "claimed_at", "cancelled_at", "delivery_status",
    }  # no token, no hash

    mail = get_mailer().to(holder.client.email)[-1]
    assert info["name"] in mail.subject
    assert f"http://testserver/claim#t={token}" in mail.body
    assert "expires on" in mail.body and "Register or log in" in mail.body
    assert "1990" not in mail.body  # no attribute values in the email
    assert len(token) >= 43  # 256 bits, URL-safe
    assert events(inv["id"]) == ["invitation_created"]


def test_only_the_token_hash_is_stored(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    inv_id = credential["invitation"]["id"]

    stored = db_exec(
        "select token_hash from credential_claim_invitations where id = cast(:i as uuid)",
        i=inv_id,
    )[0][0]
    assert stored == hashlib.sha256(token.encode()).hexdigest() != token
    assert claim(holder.client, token).status_code == 201

    for table in (
        "credential_claim_invitations", "claim_events", "credentials", "users",
        "email_verifications",
    ):
        query = f"select row_to_json(t)::text from {table} t"  # noqa: S608 - fixed table names
        dump = " ".join(r[0] for r in db_exec(query))
        assert token not in dump, table

    # nothing the issuer or student can fetch contains the token or its hash
    for body in (
        issuer.get("/api/issuer/credentials").text,
        holder.client.get("/api/wallet/credentials").text,
        issuer.get(f"/api/issuer/invitations/{inv_id}").text,
    ):
        assert token not in body and stored not in body


def test_expiry_defaults_to_14_days(issuer_setup, make_holder):
    from datetime import UTC, datetime

    issuer, _, schema = issuer_setup
    credential, _ = invite(issuer, schema, make_holder().client.email)
    expires = datetime.fromisoformat(credential["invitation"]["expires_at"])
    assert timedelta(days=13, hours=23) < expires - datetime.now(UTC) <= timedelta(days=14)


def test_invalid_input_creates_nothing(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    bad_attrs = issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": holder.client.email,
            "attributes": {"tier": "gold"},
        },
    )
    assert bad_attrs.status_code == 422
    bad_email = issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": "not-an-email",
            "attributes": DEFAULT_ATTRS,
        },
    )
    assert bad_email.status_code == 422
    assert issuer.get("/api/issuer/credentials").json()["credentials"] == []


def test_delivery_failure_is_recorded_and_can_be_retried(issuer_setup, make_holder):
    from app.mailer import get_mailer

    issuer, _, schema = issuer_setup
    holder = make_holder()
    mailer = get_mailer()
    mailer.fail = True
    try:
        res = issuer.post(
            "/api/issuer/credentials",
            json={
                "schema_id": schema["id"],
                "recipient_email": holder.client.email,
                "attributes": DEFAULT_ATTRS,
            },
        )
    finally:
        mailer.fail = False
    assert res.status_code == 201
    credential = res.json()["credential"]
    assert credential["invitation"]["delivery_status"] == "failed"

    resent = issuer.post(f"/api/issuer/credentials/{credential['id']}/invitations", json={})
    assert resent.status_code == 201
    assert resent.json()["credential"]["invitation"]["delivery_status"] == "sent"
    assert claim(holder.client, mail_token(holder.client.email, "issued you")).status_code == 201


# ---- claiming ----


def test_successful_claim(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    inv_id = credential["invitation"]["id"]

    preview = holder.client.post("/api/wallet/offers/preview", json={"token": token})
    assert preview.status_code == 200 and preview.json()["attributes"] == DEFAULT_ATTRS
    res = claim(holder.client, token)
    assert res.status_code == 201
    claimed = res.json()["credential"]
    assert claimed["status"] == "active" and claimed["leaf_index"] == 0

    wallet = holder.client.get("/api/wallet/credentials").json()["credentials"]
    assert [c["id"] for c in wallet] == [credential["id"]]
    row = db_exec(
        "select used_at is not null, claimed_by is not null "
        "from credential_claim_invitations where id = cast(:i as uuid)",
        i=inv_id,
    )[0]
    assert tuple(row) == (True, True)
    assert "claim_succeeded" in events(inv_id)
    shown = issuer.get(f"/api/issuer/invitations/{inv_id}").json()
    assert shown["invitation"]["status"] == "claimed"


def test_reused_invitation_is_rejected_and_audited(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    assert claim(holder.client, token).status_code == 201
    assert claim(holder.client, token).status_code == 409
    assert "reuse_attempt" in events(credential["invitation"]["id"])
    assert len(holder.client.get("/api/wallet/credentials").json()["credentials"]) == 1


def test_expired_invitation_is_rejected_and_audited(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    inv_id = credential["invitation"]["id"]
    db_exec(
        "update credential_claim_invitations set expires_at = now() - interval '1 minute' "
        "where id = cast(:i as uuid)",
        i=inv_id,
    )
    res = claim(holder.client, token)
    assert res.status_code == 410 and "expired" in res.json()["detail"]
    assert events(inv_id).count("invitation_expired") == 1
    assert claim(holder.client, token).status_code == 410
    assert events(inv_id).count("invitation_expired") == 1  # recorded once
    preview = holder.client.post("/api/wallet/offers/preview", json={"token": token})
    assert preview.status_code == 410
    listed = issuer.get("/api/issuer/credentials").json()["credentials"][0]
    assert listed["invitation"]["status"] == "expired" and listed["status"] == "offered"


def test_cancelled_invitation_never_becomes_valid_again(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    inv_id = credential["invitation"]["id"]

    res = issuer.post(f"/api/issuer/invitations/{inv_id}/cancel")
    assert res.status_code == 200 and res.json()["invitation"]["status"] == "cancelled"
    assert issuer.post(f"/api/issuer/invitations/{inv_id}/cancel").status_code == 409
    rejected = claim(holder.client, token)
    assert rejected.status_code == 410 and "cancelled" in rejected.json()["detail"]
    log = events(inv_id)
    assert "invitation_cancelled" in log and "claim_rejected" in log

    # a replacement invitation works; the old token still does not
    again = issuer.post(f"/api/issuer/credentials/{credential['id']}/invitations", json={})
    assert again.status_code == 201
    assert claim(holder.client, token).status_code == 410
    assert claim(holder.client, mail_token(holder.client.email, "issued you")).status_code == 201


def test_reinviting_replaces_the_open_invitation(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, old_token = invite(issuer, schema, holder.client.email)
    again = issuer.post(f"/api/issuer/credentials/{credential['id']}/invitations", json={})
    assert again.status_code == 201
    assert again.json()["credential"]["invitation"]["id"] != credential["invitation"]["id"]
    assert claim(holder.client, old_token).status_code == 410
    assert "replaced" in str(
        issuer.get(f"/api/issuer/invitations/{credential['invitation']['id']}").json()["events"]
    )


def test_a_claimed_invitation_cannot_be_cancelled(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    claim(holder.client, token)
    res = issuer.post(f"/api/issuer/invitations/{credential['invitation']['id']}/cancel")
    assert res.status_code == 409


def test_wrong_student_is_rejected_without_leaking_anything(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    owner = make_holder()
    intruder = make_holder("Intruder")
    credential, token = invite(issuer, schema, owner.client.email)

    for call in (
        lambda: claim(intruder.client, token),
        lambda: intruder.client.post("/api/wallet/offers/preview", json={"token": token}),
    ):
        res = call()
        assert res.status_code == 403
        assert "1990" not in res.text and owner.client.email not in res.text
    assert "wrong_student_attempt" in events(credential["invitation"]["id"])
    # the rightful student can still claim
    assert claim(owner.client, token).status_code == 201


def test_wrong_student_learns_nothing_about_invitation_state(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    owner, intruder = make_holder(), make_holder("Intruder")
    credential, token = invite(issuer, schema, owner.client.email)
    issuer.post(f"/api/issuer/invitations/{credential['invitation']['id']}/cancel")
    # cancelled, but a stranger still just sees "not issued to your account"
    res = claim(intruder.client, token)
    assert res.status_code == 403 and "cancel" not in res.json()["detail"]


def test_unverified_email_cannot_claim_until_verified(app, issuer_setup, zk):
    issuer, _, schema = issuer_setup
    student = register_student(app)
    _, token = invite(issuer, schema, student.email)

    login = student.post(
        "/api/auth/login", json={"email": student.email, "password": student.password}
    )
    assert login.status_code == 403 and "Verify your college email" in login.json()["detail"]
    assert claim(student, token).status_code == 401

    verify_email(student)  # verifying the one-time link is followed by a separate manual login
    Holder(student, zk, verified=False)
    assert claim(student, token).status_code == 201


def test_email_matching_ignores_case_and_whitespace(app, issuer_setup, zk):
    issuer, _, schema = issuer_setup
    student = register_student(app, f"Mixed.{secrets.token_hex(4)}@Example.COM")
    Holder(student, zk)
    credential, _ = invite(issuer, schema, f"  {student.email.upper()}  ")
    assert credential["invitation"]["invited_email"] == student.email
    assert claim(student, mail_token(student.email, "issued you")).status_code == 201


def test_claim_needs_a_wallet_identity(app, issuer_setup):
    issuer, _, schema = issuer_setup
    student = register_student(app)
    verify_email(student)
    _, token = invite(issuer, schema, student.email)
    assert claim(student, token).status_code == 409


def test_claim_requires_a_session_and_csrf(app, issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    _, token = invite(issuer, schema, holder.client.email)
    assert claim(Client(app), token).status_code == 401
    res = holder.client.http.post("/api/wallet/offers/claim", json={"token": token})
    assert res.status_code == 403  # session cookie but no CSRF header
    assert claim(holder.client, token).status_code == 201


def test_non_students_cannot_claim(issuer_setup, make_merchant):
    issuer, _, schema = issuer_setup
    merchant = make_merchant()
    _, token = invite(issuer, schema, merchant.email)
    assert claim(merchant, token).status_code == 403


def test_simultaneous_claims_only_one_succeeds(app, issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    second = Client(app)
    login = second.post(
        "/api/auth/login", json={"email": holder.client.email, "password": holder.client.password}
    )
    assert login.status_code == 200
    second.csrf = login.json()["csrf_token"]

    barrier = threading.Barrier(2)

    def attempt(client: Client) -> int:
        barrier.wait()
        return claim(client, token).status_code

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(attempt, [holder.client, second]))
    assert codes == [201, 409]
    assert len(holder.client.get("/api/wallet/credentials").json()["credentials"]) == 1
    log = events(credential["invitation"]["id"])
    assert log.count("claim_succeeded") == 1 and log.count("reuse_attempt") == 1


def test_one_open_invitation_per_credential_is_enforced_by_the_database(
    issuer_setup, make_holder
):
    from sqlalchemy.exc import IntegrityError

    issuer, info, schema = issuer_setup
    credential, _ = invite(issuer, schema, make_holder().client.email)
    with pytest.raises(IntegrityError) as exc:
        db_exec(
            "insert into credential_claim_invitations (id, credential_id, issuer_id, token_hash, "
            "invited_email, expires_at, created_at, delivery_status) values (gen_random_uuid(), "
            "cast(:c as uuid), cast(:i as uuid), :h, 'x@example.com', now() + interval '1 day', "
            "now(), 'pending')",
            c=credential["id"],
            i=info["id"],
            h="0" * 64,
        )
    assert exc.value.orig.sqlstate == "23505"  # unique violation, not a missing column


# ---- public lookup ----


def test_lookup_explains_the_invitation_without_leaking_attributes(
    issuer_setup, make_holder, client
):
    issuer, info, schema = issuer_setup
    holder = make_holder()
    _, token = invite(issuer, schema, holder.client.email)

    def lookup(t: str) -> dict:
        return client.post("/api/invitations/lookup", json={"token": t}).json()

    pending = lookup(token)
    assert pending["state"] == "pending" and pending["college"] == info["name"]
    assert holder.client.email not in str(pending)
    assert pending["invited_email_hint"].endswith("@example.com")
    assert "attributes" not in pending and "1990" not in str(pending)
    assert lookup("z" * 43) == {"state": "invalid"}

    claim(holder.client, token)
    assert lookup(token) == {"state": "claimed"}


def test_lookup_reports_cancelled_and_expired(issuer_setup, make_holder, client):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    first, token_a = invite(issuer, schema, holder.client.email)
    issuer.post(f"/api/issuer/invitations/{first['invitation']['id']}/cancel")
    second, token_b = invite(issuer, schema, holder.client.email)
    db_exec(
        "update credential_claim_invitations set expires_at = now() - interval '1 hour' "
        "where id = cast(:i as uuid)",
        i=second["invitation"]["id"],
    )

    def state(t: str) -> str:
        return client.post("/api/invitations/lookup", json={"token": t}).json()["state"]

    assert (state(token_a), state(token_b)) == ("cancelled", "expired")


# ---- issuer-side access control ----


def test_other_colleges_cannot_see_or_cancel_invitations(issuer_setup, make_college, make_holder):
    issuer, _, schema = issuer_setup
    credential, _ = invite(issuer, schema, make_holder().client.email)
    inv_id = credential["invitation"]["id"]
    rival = make_college()
    assert rival.get(f"/api/issuer/invitations/{inv_id}").status_code == 404
    assert rival.post(f"/api/issuer/invitations/{inv_id}/cancel").status_code == 404
    reinvite = rival.post(f"/api/issuer/credentials/{credential['id']}/invitations", json={})
    assert reinvite.status_code == 404
    assert rival.get("/api/issuer/credentials").json()["credentials"] == []
    # and the original is untouched
    detail = issuer.get(f"/api/issuer/invitations/{inv_id}").json()
    assert detail["invitation"]["status"] == "pending"


def test_students_and_anonymous_cannot_use_issuer_invitation_endpoints(
    issuer_setup, make_holder, client
):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    credential, _ = invite(issuer, schema, holder.client.email)
    inv_id = credential["invitation"]["id"]
    assert holder.client.post(f"/api/issuer/invitations/{inv_id}/cancel").status_code == 403
    assert holder.client.get(f"/api/issuer/invitations/{inv_id}").status_code == 403
    assert client.post(f"/api/issuer/invitations/{inv_id}/cancel").status_code == 401


def test_suspended_and_pending_colleges_cannot_issue(
    issuer_setup, make_college, make_admin, make_holder
):
    issuer, info, schema = issuer_setup
    holder = make_holder()
    credential, _ = invite(issuer, schema, holder.client.email)
    suspended = make_admin().post(
        f"/api/admin/colleges/{info['id']}/suspend", json={"reason": "Audit in progress"}
    )
    assert suspended.status_code == 200, suspended.text

    body = {
        "schema_id": schema["id"],
        "recipient_email": holder.client.email,
        "attributes": DEFAULT_ATTRS,
    }
    assert issuer.post("/api/issuer/credentials", json=body).status_code == 403
    resend = issuer.post(f"/api/issuer/credentials/{credential['id']}/invitations", json={})
    assert resend.status_code == 403
    upload = csv_upload(issuer, schema, bulk_csv(f"a@example.com,A,{ATTR_ROW}"))
    assert upload.status_code == 403
    # cancelling is still allowed: it only reduces risk
    cancel = issuer.post(f"/api/issuer/invitations/{credential['invitation']['id']}/cancel")
    assert cancel.status_code == 200

    pending = make_college(approve=False)
    assert csv_upload(pending, schema, bulk_csv(f"a@example.com,A,{ATTR_ROW}")).status_code == 403


def test_deleting_an_offer_cancels_it_for_good(issuer_setup, make_holder):
    issuer, info, schema = issuer_setup
    holder = make_holder()
    credential, token = invite(issuer, schema, holder.client.email)
    assert issuer.delete(f"/api/issuer/credentials/{credential['id']}").status_code == 204
    assert claim(holder.client, token).status_code == 404
    cancelled = db_exec(
        "select count(*) from claim_events where event_type = 'invitation_cancelled' "
        "and issuer_id = cast(:i as uuid)",
        i=info["id"],
    )[0][0]
    assert cancelled >= 1


# ---- bulk CSV issuance ----


def test_bulk_issues_every_valid_row(issuer_setup):
    issuer, _, schema = issuer_setup
    emails = [f"s{i}-{secrets.token_hex(3)}@example.com" for i in range(3)]
    res = csv_upload(
        issuer, schema, bulk_csv(*[f"{e},Student {i},{ATTR_ROW}" for i, e in enumerate(emails)])
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["summary"] == {"total": 3, "issued": 3, "invalid": 0, "duplicate": 0, "failed": 0}
    assert all(r["status"] == "issued" and r["delivery"] == "sent" for r in body["rows"])
    for email in emails:
        assert email not in res.text  # the report only carries masked addresses
        assert mail_token(email, "issued you")
    listed = issuer.get("/api/issuer/credentials").json()["credentials"]
    assert len(listed) == 3 and all(c["invitation"]["status"] == "pending" for c in listed)


def test_bulk_invitation_can_be_claimed(app, issuer_setup, zk):
    issuer, _, schema = issuer_setup
    student = register_student(app)
    Holder(student, zk)
    csv_upload(issuer, schema, bulk_csv(f"{student.email},Pat,{ATTR_ROW}"))
    assert claim(student, mail_token(student.email, "issued you")).status_code == 201
    got = student.get("/api/wallet/credentials").json()["credentials"][0]
    assert got["attributes"]["country"] == "IN" and got["attributes"]["tier"] == 3


def test_bulk_reports_each_row_and_isolates_failures(issuer_setup):
    issuer, _, schema = issuer_setup
    good = f"good-{secrets.token_hex(3)}@example.com"
    dup = f"dup-{secrets.token_hex(3)}@example.com"
    content = bulk_csv(
        f"{good},Good,{ATTR_ROW}",  # line 2
        f"not-an-email,Bad,{ATTR_ROW}",  # 3
        f"{dup},Dup one,{ATTR_ROW}",  # 4
        f"{dup.upper()},Dup two,{ATTR_ROW}",  # 5
        f"late-{secrets.token_hex(3)}@example.com,Late,not-a-date,IN,3,true",  # 6
        f"tier-{secrets.token_hex(3)}@example.com,Tier,1990-05-17,IN,three,true",  # 7
        f"flag-{secrets.token_hex(3)}@example.com,Flag,1990-05-17,IN,3,maybe",  # 8
        f"short-{secrets.token_hex(3)}@example.com,Short,1990-05-17",  # 9
    )
    body = csv_upload(issuer, schema, content).json()
    assert body["summary"] == {"total": 8, "issued": 2, "invalid": 5, "duplicate": 1, "failed": 0}
    by_row = {r["row"]: r for r in body["rows"]}
    assert by_row[2]["status"] == "issued"
    assert by_row[3]["status"] == "invalid" and "email" in by_row[3]["error"].lower()
    assert by_row[4]["status"] == "issued"
    assert by_row[5]["status"] == "duplicate" and "more than once" in by_row[5]["error"]
    assert "date" in by_row[6]["error"].lower()
    assert "whole number" in by_row[7]["error"]
    assert "true or false" in by_row[8]["error"]
    assert "columns" in by_row[9]["error"]
    assert len(issuer.get("/api/issuer/credentials").json()["credentials"]) == 2


def test_bulk_rejects_duplicates_of_existing_credentials(issuer_setup, make_holder):
    issuer, _, schema = issuer_setup
    holder = make_holder()
    invite(issuer, schema, holder.client.email)
    body = csv_upload(issuer, schema, bulk_csv(f"{holder.client.email},X,{ATTR_ROW}")).json()
    assert body["summary"]["duplicate"] == 1 and body["summary"]["issued"] == 0


@pytest.mark.parametrize(
    ("content", "fragment"),
    [
        (b"", "empty"),
        (f"email,{ATTR_COLUMNS}\n", "no rows"),
        (b"\xff\xfe\x00\x00binary", "utf-8"),
        ("email,name\na@example.com,A\n", "missing column"),
        (f"email,{ATTR_COLUMNS},extra\na@example.com,{ATTR_ROW},1\n", "unknown column"),
        (f"name,{ATTR_COLUMNS}\nA,{ATTR_ROW}\n", "'email' column"),
        (f"email,email,{ATTR_COLUMNS}\na@example.com,a@example.com,{ATTR_ROW}\n", "duplicate"),
        (f'email,{ATTR_COLUMNS}\n"unterminated,{ATTR_ROW}\n', "csv"),
    ],
)
def test_bulk_rejects_malformed_files(issuer_setup, content, fragment):
    issuer, _, schema = issuer_setup
    res = csv_upload(issuer, schema, content)
    assert res.status_code == 422, res.text
    assert fragment in res.json()["detail"].lower()
    assert issuer.get("/api/issuer/credentials").json()["credentials"] == []


def test_bulk_enforces_size_and_row_limits(issuer_setup):
    issuer, _, schema = issuer_setup
    big = "x" * (300 * 1024)
    assert csv_upload(issuer, schema, f"email,{ATTR_COLUMNS}\n{big}\n").status_code == 413
    rows = [f"u{i}@example.com,{ATTR_ROW}" for i in range(201)]
    res = csv_upload(issuer, schema, "\n".join([f"email,{ATTR_COLUMNS}", *rows]))
    assert res.status_code == 422 and "at most 200" in res.json()["detail"]
    assert issuer.get("/api/issuer/credentials").json()["credentials"] == []


def test_bulk_accepts_a_bom_and_crlf_line_endings(issuer_setup):
    issuer, _, schema = issuer_setup
    email = f"bom-{secrets.token_hex(3)}@example.com"
    content = ("﻿" + f"email,{ATTR_COLUMNS}\r\n{email},{ATTR_ROW}\r\n").encode()
    assert csv_upload(issuer, schema, content).json()["summary"]["issued"] == 1


def test_bulk_cannot_use_another_colleges_schema(issuer_setup, make_college):
    _, _, schema = issuer_setup
    rival = make_college()
    res = csv_upload(rival, schema, bulk_csv(f"a@example.com,A,{ATTR_ROW}"))
    assert res.status_code == 404


def test_bulk_rejects_a_past_expiry(issuer_setup):
    issuer, _, schema = issuer_setup
    res = csv_upload(
        issuer,
        schema,
        bulk_csv(f"a-{secrets.token_hex(3)}@example.com,A,{ATTR_ROW}"),
        expires_on="2001-01-01",
    )
    assert res.status_code == 422


def test_bulk_treats_formula_like_text_as_inert_data(issuer_setup):
    issuer, _, schema = issuer_setup
    email = f"f-{secrets.token_hex(3)}@example.com"
    res = csv_upload(issuer, schema, bulk_csv(f'{email},"=HYPERLINK(""http://x"")",{ATTR_ROW}'))
    assert res.json()["summary"]["issued"] == 1
    # the API answers with JSON, never a spreadsheet; the UI sanitises downloadable reports
    assert res.headers["content-type"].startswith("application/json")


# ---- email verification ----


def test_registering_a_student_sends_a_verification_link(app):
    student = register_student(app)
    assert student.user["email_verified"] is False
    assert student.http.cookies.get("pp_session") is None
    token = mail_token(student.email, "Verify your")
    stored = db_exec(
        "select v.token_hash from email_verifications v join users u on u.id = v.user_id "
        "where u.email = :e",
        e=student.email,
    )[0][0]
    assert stored == hashlib.sha256(token.encode()).hexdigest()
    verify_email(student)
    assert student.get("/api/auth/me").json()["user"]["email_verified"] is True


def test_verification_tokens_are_single_use_and_expire(app):
    student = register_student(app)
    token = mail_token(student.email, "Verify your")
    anon = Client(app)  # opening the link in another browser works too
    assert anon.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert anon.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    assert anon.post("/api/auth/verify-email", json={"token": "q" * 43}).status_code == 400

    other = register_student(app)
    stale = mail_token(other.email, "Verify your")
    db_exec(
        "update email_verifications set expires_at = now() - interval '1 minute' "
        "where user_id = (select id from users where email = :e)",
        e=other.email,
    )
    assert anon.post("/api/auth/verify-email", json={"token": stale}).status_code == 400


def test_resend_verification_has_a_cooldown_and_replaces_the_old_link(app):
    student = register_student(app)
    first = mail_token(student.email, "Verify your")
    initial_count = len(__import__("app.mailer", fromlist=["get_mailer"]).get_mailer().to(student.email))
    # The endpoint is public and returns the same response during cooldown.
    immediate = student.post(
        "/api/auth/resend-verification", json={"email": student.email}
    )
    assert immediate.status_code == 200
    assert len(__import__("app.mailer", fromlist=["get_mailer"]).get_mailer().to(student.email)) == initial_count
    db_exec(
        "update email_verifications set created_at = now() - interval '5 minutes' "
        "where user_id = (select id from users where email = :e)",
        e=student.email,
    )
    assert student.post(
        "/api/auth/resend-verification", json={"email": student.email}
    ).status_code == 200
    second = mail_token(student.email, "Verify your")
    assert first != second
    assert student.post("/api/auth/verify-email", json={"token": first}).status_code == 400
    assert student.post("/api/auth/verify-email", json={"token": second}).status_code == 200
    verified_resend = student.post(
        "/api/auth/resend-verification", json={"email": student.email}
    )
    assert verified_resend.status_code == 200
    assert verified_resend.json() == immediate.json()


# ---- logging and mailer ----


def test_tokens_never_reach_the_logs(issuer_setup, make_holder, caplog):
    caplog.set_level(logging.DEBUG)
    issuer, _, schema = issuer_setup
    holder = make_holder()
    _, token = invite(issuer, schema, holder.client.email)
    claim(holder.client, token)
    claim(holder.client, token)
    assert token not in caplog.text


def test_console_mailer_masks_tokens_in_logs_but_writes_a_dev_outbox(tmp_path, caplog):
    from app.config import get_settings
    from app.mailer import ConsoleMailer, Message

    settings = get_settings().model_copy(update={"dev_outbox_dir": tmp_path / "outbox"})
    token = secrets.token_urlsafe(32)
    caplog.set_level(logging.INFO)
    ConsoleMailer(settings).send(
        Message("someone@example.com", "Hi", f"Open http://localhost/claim#t={token} now")
    )
    assert token not in caplog.text and f"#t={token[:4]}…" in caplog.text
    assert "someone@example.com" not in caplog.text
    files = list((tmp_path / "outbox").iterdir())
    assert len(files) == 1 and token in files[0].read_text()
    assert files[0].stat().st_mode & 0o777 == 0o600


def test_smtp_backend_fails_safely(caplog):
    from app.config import get_settings
    from app.mailer import MailConfigError, Message, SmtpMailer, UnavailableMailer

    base = get_settings()
    with pytest.raises(MailConfigError):
        SmtpMailer(base.model_copy(update={"smtp_host": "", "mail_from": ""}))
    with pytest.raises(MailConfigError):  # username without a password
        SmtpMailer(
            base.model_copy(
                update={"smtp_host": "h", "mail_from": "a@b.co", "smtp_username": "u"}
            )
        )
    assert UnavailableMailer("x").send(Message("a@b.co", "s", "b")) is False

    mailer = SmtpMailer(
        base.model_copy(
            update={
                "smtp_host": "127.0.0.1",
                "smtp_port": 1,
                "mail_from": "a@b.co",
                "smtp_timeout_seconds": 2,
            }
        )
    )
    assert mailer.send(Message("a@b.co", "s", "b")) is False  # unreachable server
    injected = Message("a@b.co\r\nBcc: evil@x.co", "s", "b")
    assert mailer.send(injected) is False  # rejected before any connection is made


def test_mail_backend_settings_are_validated():
    from app.config import Settings

    base = {"secret_key": "k" * 32, "database_url": "postgresql+psycopg://u:p@h/d"}
    with pytest.raises(ValueError, match="smtp in production"):
        Settings(environment="production", mail_backend="console", **base)
    with pytest.raises(ValueError, match="only allowed when ENVIRONMENT=test"):
        Settings(environment="development", mail_backend="memory", **base)
    assert Settings(environment="production", mail_backend="smtp", **base).mail_backend == "smtp"


# ---- integration with the unchanged cryptography ----


def test_register_claim_prove_verify_end_to_end(app, issuer_setup, make_merchant, zk, client):
    """A student invited *before* having an account registers, verifies, claims, proves and
    is verified - through the original signing, Merkle registry and Groth16 path."""
    from .test_flow import AGE_18, make_request, present

    issuer, _, schema = issuer_setup
    email = f"{secrets.token_hex(5)}@example.com"
    _, token = invite(issuer, schema, email)  # no account exists yet

    student = register_student(app, email)
    holder = Holder(student, zk)  # verifies the email and creates the wallet identity
    claimed = claim(student, token)
    assert claimed.status_code == 201
    credential = claimed.json()["credential"]
    assert student.get("/api/wallet/credentials").json()["credentials"][0]["id"] == credential["id"]

    request = make_request(make_merchant(), schema, AGE_18)
    res, _ = present(client, holder, credential, request["id"])
    assert res is not None and res.status_code == 201, res.text
    assert res.json()["verified"] is True


def test_login_then_claim_flow(app, issuer_setup, zk):
    issuer, _, schema = issuer_setup
    student = register_student(app)
    Holder(student, zk)
    _, token = invite(issuer, schema, student.email)

    returning = Client(app)  # opens the link later in a new browser, signs in, claims
    res = returning.post(
        "/api/auth/login", json={"email": student.email, "password": student.password}
    )
    assert res.status_code == 200
    returning.csrf = res.json()["csrf_token"]
    assert res.json()["user"]["email_verified"] is True
    assert claim(returning, token).status_code == 201
    assert len(returning.get("/api/wallet/credentials").json()["credentials"]) == 1
