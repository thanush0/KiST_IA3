"""Roles, college registration, administrator approval and its effect on issuing."""

import pytest

from .conftest import (
    AGE_FIELDS,
    DEFAULT_ATTRS,
    PDF_BYTES,
    Client,
    college_form,
    issue,
    mail_token,
    register_college,
)

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def post_college(app, files, **overrides):
    return Client(app).http.post(
        "/api/colleges/register", data=college_form(**overrides), files=files
    )


def doc(name="proof.pdf", data=PDF_BYTES, kind="application/pdf"):
    return ("documents", (name, data, kind))


# ---- registration ----


def test_college_registration_creates_pending_college(app, make_admin):
    before = make_admin().get("/api/admin/stats").json()["colleges"]
    college = register_college(app)
    assert college.user["role"] == "college"
    issuer = college.get("/api/issuer").json()["issuer"]
    assert issuer["status"] == "PENDING_VERIFICATION"
    assert issuer["application"]["college_type"] == "Autonomous College"
    assert issuer["application"]["contact_number"] == "+91 98765 43210"
    assert "privateKey" not in str(issuer) and "encrypted" not in str(issuer)
    after = make_admin().get("/api/admin/stats").json()["colleges"]
    assert after["pending"] == before["pending"] + 1
    assert after["total"] == before["total"] + 1


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"college_type": "Casino"}, "college_type"),
        ({"website": "javascript:alert(1)"}, "website"),
        ({"website": "college.example.edu"}, "website"),
        ({"email": "not-an-email"}, "email"),
        ({"password": "short"}, "password"),
        ({"contact_number": "call me"}, "contact_number"),
        ({"college_name": "X"}, "college_name"),
        ({"admin_name": ""}, "admin_name"),
    ],
)
def test_college_registration_validation(app, override, fragment):
    res = post_college(app, [doc()], **override)
    assert res.status_code == 422 and fragment in res.json()["detail"]


def test_college_registration_requires_valid_documents(app):
    assert post_college(app, []).status_code == 422
    # a script renamed to .pdf is rejected: type comes from the content, not the name
    fake = doc("evil.pdf", b"<script>alert(1)</script>", "application/pdf")
    assert post_college(app, [fake]).status_code == 422
    assert post_college(app, [doc("a.exe", b"MZ\x90\x00" + b"\x00" * 64)]).status_code == 422
    assert post_college(app, [doc("empty.pdf", b"")]).status_code == 422
    too_many = [doc(f"{i}.pdf") for i in range(6)]
    assert post_college(app, too_many).status_code == 422
    big = doc("big.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024))
    assert post_college(app, [big]).status_code == 413
    ok = post_college(app, [doc(), doc("b.png", PNG_BYTES, "image/png"), doc("c.jpg", JPEG_BYTES)])
    assert ok.status_code == 201


def test_college_registration_rejects_duplicate_email(app):
    first = register_college(app)
    res = post_college(app, [doc()], email=first.email)
    assert res.status_code == 409


def test_failed_registration_leaves_no_account(app):
    email = "ghost@college.example.edu"
    assert post_college(app, [doc("x.pdf", b"nope")], email=email).status_code == 422
    login = Client(app).post("/api/auth/login", json={"email": email, "password": "whatever-1234"})
    assert login.status_code == 401


@pytest.mark.parametrize("role", ["admin", "college", "root", ""])
def test_self_registration_cannot_claim_privileged_roles(client, role):
    res = client.post(
        "/api/auth/register",
        json={"email": "x@example.com", "name": "X", "password": "a-long-password-1", "role": role},
    )
    assert res.status_code == 422


def test_registration_roles(client, make_user):
    assert make_user("S").user["role"] == "student"
    # merchants register through their own reviewed flow, never through /auth/register
    res = client.post(
        "/api/auth/register",
        json={"email": "m@example.com", "name": "M", "password": "x" * 12, "role": "merchant"},
    )
    assert res.status_code == 422
    # role cannot be changed through profile updates
    student = make_user("S2")
    student.patch("/api/auth/profile", json={"name": "S2", "role": "admin"})
    assert student.get("/api/auth/me").json()["user"]["role"] == "student"


# ---- pending colleges cannot issue ----


def test_pending_college_cannot_issue(app, make_holder):
    college = register_college(app)
    assert (
        college.post(
            "/api/issuer/schemas", json={"name": "Identity", "fields": AGE_FIELDS}
        ).status_code
        == 403
    )
    res = college.post(
        "/api/issuer/credentials",
        json={
            "schema_id": "00000000-0000-0000-0000-000000000000",
            "recipient_email": "r@example.com",
            "attributes": {},
        },
    )
    assert res.status_code == 403 and "awaiting administrator approval" in res.json()["detail"]
    # but it can view its own application and update its public profile
    assert college.get("/api/issuer").status_code == 200
    assert college.patch("/api/issuer", json={"website": "https://x.example"}).status_code == 200


# ---- administrator workflow ----


def test_admin_login_and_dashboard(make_admin):
    admin = make_admin()
    assert admin.get("/api/auth/me").json()["user"]["role"] == "admin"
    stats = admin.get("/api/admin/stats").json()
    assert set(stats["colleges"]) == {"total", "pending", "approved", "rejected", "suspended"}
    for key in ("credentials_issued", "students", "merchants", "verification_requests"):
        assert isinstance(stats[key], int)


def test_approve_reject_suspend_reactivate(app, make_admin, make_holder):
    admin = make_admin()
    college = register_college(app)
    cid = college.get("/api/issuer").json()["issuer"]["id"]
    pending = admin.get("/api/admin/colleges", params={"status": "PENDING_VERIFICATION"}).json()
    assert cid in [c["id"] for c in pending["colleges"]]

    # states that make no sense are refused
    assert admin.post(f"/api/admin/colleges/{cid}/reactivate").status_code == 409
    assert admin.post(f"/api/admin/colleges/{cid}/suspend", json={"reason": "x"}).status_code == 409
    assert admin.post(f"/api/admin/colleges/{cid}/reject", json={}).status_code == 422
    assert admin.post(f"/api/admin/colleges/{cid}/reject", json={"reason": "  "}).status_code == 422

    approved = admin.post(f"/api/admin/colleges/{cid}/approve")
    assert approved.status_code == 200 and approved.json()["college"]["status"] == "APPROVED"
    assert admin.post(f"/api/admin/colleges/{cid}/approve").status_code == 409
    assert (
        college.post(
            "/api/issuer/schemas", json={"name": "Identity", "fields": AGE_FIELDS}
        ).status_code
        == 201
    )

    assert admin.post(f"/api/admin/colleges/{cid}/suspend", json={}).status_code == 422
    suspended = admin.post(f"/api/admin/colleges/{cid}/suspend", json={"reason": "Audit open"})
    assert suspended.json()["college"]["status"] == "SUSPENDED"
    assert college.get("/api/issuer").json()["issuer"]["status_reason"] == "Audit open"
    blocked = college.post("/api/issuer/schemas", json={"name": "Other", "fields": AGE_FIELDS})
    assert blocked.status_code == 403 and "suspended" in blocked.json()["detail"]

    assert admin.post(f"/api/admin/colleges/{cid}/reactivate").json()["college"]["status"] == (
        "APPROVED"
    )
    assert (
        college.post(
            "/api/issuer/schemas", json={"name": "Other", "fields": AGE_FIELDS}
        ).status_code
        == 201
    )


def test_rejected_college_stays_blocked(app, make_admin):
    admin = make_admin()
    college = register_college(app)
    cid = college.get("/api/issuer").json()["issuer"]["id"]
    res = admin.post(f"/api/admin/colleges/{cid}/reject", json={"reason": "Documents unreadable"})
    assert res.json()["college"]["status"] == "REJECTED"
    assert college.get("/api/issuer").json()["issuer"]["status_reason"] == "Documents unreadable"
    assert (
        college.post(
            "/api/issuer/schemas", json={"name": "Identity", "fields": AGE_FIELDS}
        ).status_code
        == 403
    )
    assert admin.post(f"/api/admin/colleges/{cid}/approve").status_code == 409


def test_suspension_stops_claims_requests_and_verification(
    issuer_setup, make_holder, make_merchant, make_admin, client
):
    from .test_flow import make_request

    issuer, info, schema = issuer_setup
    admin = make_admin()
    holder = make_holder()
    credential = issue(issuer, schema, holder)
    merchant = make_merchant()
    request = make_request(merchant, schema, [])
    issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": holder.client.email,
            "attributes": DEFAULT_ATTRS,
        },
    ).json()["credential"]

    assert (
        admin.post(
            f"/api/admin/colleges/{info['id']}/suspend", json={"reason": "Fraud report"}
        ).status_code
        == 200
    )

    # existing credentials no longer verify
    assert client.post(f"/api/requests/{request['id']}/challenge").status_code == 409
    # unclaimed offers cannot be turned into signed credentials
    claim = holder.client.post(
        "/api/wallet/offers/claim",
        json={"token": mail_token(holder.client.email, "issued you")},
    )
    assert claim.status_code == 403
    # not offered to merchants any more
    catalogue = merchant.get("/api/schemas").json()["schemas"]
    assert all(entry["issuer"]["id"] != info["id"] for entry in catalogue)
    again = merchant.post(
        "/api/verifier/requests",
        json={"name": "Req", "schema_id": schema["id"], "predicates": []},
    )
    assert again.status_code == 409
    # the college can still revoke what it already issued
    revoke = issuer.post(f"/api/issuer/credentials/{credential['id']}/revoke", json={})
    assert revoke.status_code == 200

    admin.post(f"/api/admin/colleges/{info['id']}/reactivate")
    assert client.post(f"/api/requests/{request['id']}/challenge").status_code == 201


def test_documents_download_is_admin_only_and_safe(app, make_admin, make_user):
    college = register_college(app)
    cid = college.get("/api/issuer").json()["issuer"]["id"]
    admin = make_admin()
    detail = admin.get(f"/api/admin/colleges/{cid}").json()
    assert detail["college"]["accreditation"] == "NAAC A+"
    assert detail["college"]["account_email"] == college.email
    (document,) = detail["documents"]
    assert document["content_type"] == "application/pdf" and "data" not in document
    res = admin.get(f"/api/admin/colleges/{cid}/documents/{document['id']}")
    assert res.status_code == 200 and res.content == PDF_BYTES
    assert res.headers["content-disposition"].startswith("attachment")
    assert res.headers["content-type"] == "application/pdf"
    assert "sandbox" in res.headers["content-security-policy"]

    url = f"/api/admin/colleges/{cid}/documents/{document['id']}"
    assert college.get(url).status_code == 403
    assert make_user().get(url).status_code == 403
    assert Client(app).get(url).status_code == 401
    # a document id from one college cannot be fetched through another college's URL
    other = register_college(app).get("/api/issuer").json()["issuer"]["id"]
    assert admin.get(f"/api/admin/colleges/{other}/documents/{document['id']}").status_code == 404


def test_audit_log_and_activity(app, make_admin, make_holder):
    admin = make_admin()
    college = register_college(app)
    cid = college.get("/api/issuer").json()["issuer"]["id"]
    admin.post(f"/api/admin/colleges/{cid}/approve")
    admin.post(f"/api/admin/colleges/{cid}/suspend", json={"reason": "Check"})

    log = admin.get("/api/admin/audit-log").json()
    mine = [e for e in log["entries"] if e["target_id"] == cid]
    assert [e["action"] for e in mine][:2] == ["college.suspend", "college.approve"]
    assert mine[0]["admin"] == "Platform Admin" and mine[0]["detail"]["reason"] == "Check"
    assert admin.get("/api/admin/audit-log", params={"limit": 0}).status_code == 422

    activity = admin.get(f"/api/admin/colleges/{cid}/activity").json()
    assert activity["credentials"] == {"offered": 0, "active": 0, "revoked": 0}
    assert [h["action"] for h in activity["history"]][:2] == ["college.suspend", "college.approve"]


def test_activity_hides_student_data(issuer_setup, make_holder, make_admin):
    issuer, info, schema = issuer_setup
    issue(issuer, schema, make_holder())
    activity = make_admin().get(f"/api/admin/colleges/{info['id']}/activity").json()
    assert activity["credentials"]["active"] == 1
    flat = str(activity)
    assert "holder@example.com" not in flat and "1990-05-17" not in flat


# ---- role boundaries ----


@pytest.mark.parametrize(
    ("role", "allowed", "denied"),
    [
        (
            "student",
            ["/api/wallet/credentials"],
            ["/api/admin/stats", "/api/issuer", "/api/verifier/requests"],
        ),
        (
            "merchant",
            ["/api/verifier/requests"],
            ["/api/admin/stats", "/api/issuer", "/api/wallet/credentials"],
        ),
    ],
)
def test_role_boundaries_for_self_service_accounts(make_user, role, allowed, denied):
    user = make_user("Role Test", role=role)
    for url in allowed:
        assert user.get(url).status_code == 200, url
    for url in denied:
        assert user.get(url).status_code == 403, url


def test_college_and_admin_role_boundaries(app, make_admin):
    college = register_college(app)
    for url in (
        "/api/admin/stats",
        "/api/admin/colleges",
        "/api/admin/audit-log",
        "/api/wallet/credentials",
        "/api/verifier/requests",
    ):
        assert college.get(url).status_code == 403, url
    cid = college.get("/api/issuer").json()["issuer"]["id"]
    assert college.post(f"/api/admin/colleges/{cid}/approve").status_code == 403  # no self-approval

    admin = make_admin()
    for url in ("/api/issuer", "/api/wallet/credentials", "/api/verifier/requests"):
        assert admin.get(url).status_code == 403, url


def test_admin_endpoints_require_authentication(client):
    for method, url in [
        ("GET", "/api/admin/stats"),
        ("GET", "/api/admin/colleges"),
        ("POST", "/api/admin/colleges/00000000-0000-0000-0000-000000000000/approve"),
    ]:
        assert client.request(method, url).status_code == 401


def test_admin_actions_need_csrf(make_admin, app, client):
    admin = make_admin()
    cid = register_college(app).get("/api/issuer").json()["issuer"]["id"]
    admin.csrf = None
    res = admin.post(f"/api/admin/colleges/{cid}/approve")
    assert res.status_code == 403 and "CSRF" in res.json()["detail"]


# ---- administrator provisioning (server-side only) ----


def test_create_admin_cli_rules(database):
    from app.cli import create_admin

    with pytest.raises(SystemExit, match="12"):
        create_admin("short-pass@proofpass.example", "A", "short")
    with pytest.raises(SystemExit, match="valid email"):
        create_admin("nope", "A", "a-very-long-password-1")
    email = "dupe-admin@proofpass.example"
    create_admin(email, "Dupe", "a-very-long-password-1")
    with pytest.raises(SystemExit, match="already exists"):
        create_admin(email, "Dupe", "a-very-long-password-1")
