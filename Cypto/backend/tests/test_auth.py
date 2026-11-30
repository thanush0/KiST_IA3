from sqlalchemy import text

from app.db import get_engine
from app.ratelimit import limiter


def test_register_login_logout(client):
    from .conftest import ensure_approved_student_domain, mail_token

    ensure_approved_student_domain(client.app)
    client.email = "ada-test@example.com"
    client.password = "a-long-password-1"
    registered = client.post(
        "/api/auth/register",
        json={"email": client.email, "name": "Ada Lovelace", "password": client.password},
    )
    assert registered.status_code == 201
    assert registered.json()["registered"] is True
    assert client.http.cookies.get("pp_session") is None  # no automatic login
    assert client.get("/api/auth/me").status_code == 401

    unverified = client.post(
        "/api/auth/login", json={"email": client.email, "password": client.password}
    )
    assert unverified.status_code == 403
    assert "Verify your college email" in unverified.json()["detail"]

    token = mail_token(client.email, "Verify your")
    verify = client.post("/api/auth/verify-email", json={"token": token})
    assert verify.status_code == 200
    assert client.http.cookies.get("pp_session") is None  # verification also does not log in

    bad = client.post("/api/auth/login", json={"email": client.email, "password": "wrong-pass"})
    assert bad.status_code == 401
    unknown = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-pass"}
    )
    assert unknown.status_code == 401
    assert unknown.json() == bad.json()  # no account enumeration

    ok = client.post(
        "/api/auth/login", json={"email": client.email.upper(), "password": client.password}
    )
    assert ok.status_code == 200
    client.csrf = ok.json()["csrf_token"]
    assert ok.json()["user"]["name"] == "Ada Lovelace"
    assert ok.json()["user"]["email_verified"] is True
    assert ok.json()["user"]["issuer_id"]
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_session_cookie_flags_and_password_storage(client):
    client.register()
    cookie = next(c for c in client.http.cookies.jar if c.name == "pp_session")
    assert cookie.has_nonstandard_attr("HttpOnly")
    assert cookie.get_nonstandard_attr("SameSite", "").lower() == "lax"
    with get_engine().connect() as conn:
        row = conn.execute(
            text("select password_hash from users where email = :e"), {"e": client.email}
        ).one()
        stored_tokens = conn.execute(text("select token_hash from sessions")).scalars().all()
    assert row.password_hash.startswith("scrypt$")
    assert client.password not in row.password_hash
    assert cookie.value not in stored_tokens  # only hashes are stored


def test_registration_validation(client):
    def register(**overrides):
        body = {"email": "valid@example.com", "name": "Name", "password": "long-enough-pw"}
        return client.post("/api/auth/register", json={**body, **overrides})

    assert register(email="not-an-email").status_code == 422
    assert register(password="short").status_code == 422
    assert register(name="   ").status_code == 422
    assert "detail" in register(password="short").json()

    client.register()
    dup = client.http.post(
        "/api/auth/register",
        json={"email": client.email, "name": "Dup", "password": "long-enough-pw"},
    )
    assert dup.status_code == 409


def test_csrf_token_required_for_state_changes(client):
    client.register()
    no_token = client.patch("/api/auth/profile", json={"name": "X"}, headers={"x-csrf-token": ""})
    assert no_token.status_code == 403
    wrong = client.patch("/api/auth/profile", json={"name": "X"}, headers={"x-csrf-token": "nope"})
    assert wrong.status_code == 403
    ok = client.patch("/api/auth/profile", json={"name": "New Name"})
    assert ok.status_code == 200 and ok.json()["user"]["name"] == "New Name"


def test_cross_origin_requests_blocked(client):
    client.register()
    res = client.patch(
        "/api/auth/profile", json={"name": "Evil"}, headers={"origin": "https://evil.example"}
    )
    assert res.status_code == 403
    same = client.patch(
        "/api/auth/profile", json={"name": "Fine"}, headers={"origin": "http://testserver"}
    )
    assert same.status_code == 200


def test_change_password_signs_out_other_sessions(client, app):
    from .conftest import Client

    client.register()
    other = Client(app)
    res = other.post("/api/auth/login", json={"email": client.email, "password": client.password})
    other.csrf = res.json()["csrf_token"]
    assert other.get("/api/auth/me").status_code == 200

    wrong = client.post(
        "/api/auth/change-password",
        json={"current_password": "not-the-password", "new_password": "brand-new-password"},
    )
    assert wrong.status_code == 400
    ok = client.post(
        "/api/auth/change-password",
        json={"current_password": client.password, "new_password": "brand-new-password"},
    )
    assert ok.status_code == 204
    assert client.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    relog = other.post(
        "/api/auth/login", json={"email": client.email, "password": "brand-new-password"}
    )
    assert relog.status_code == 200


def test_security_headers_and_errors(client):
    res = client.get("/api/auth/me")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
    assert res.headers["cache-control"] == "no-store"
    missing = client.get("/api/does-not-exist")
    assert missing.status_code == 404 and missing.json() == {"detail": "Not found"}


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200 and res.json() == {"status": "ok", "zk": True}


def test_login_rate_limit(client):
    limiter.reset()
    limiter.enabled = True
    try:
        codes = [
            client.post(
                "/api/auth/login", json={"email": "a@example.com", "password": "guess-guess"}
            ).status_code
            for _ in range(12)
        ]
    finally:
        limiter.enabled = False
        limiter.reset()
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]


def test_public_resend_verification_does_not_disclose_accounts(client):
    from .conftest import ensure_approved_student_domain

    ensure_approved_student_domain(client.app)
    email = "resend-test@example.com"
    password = "a-long-password-1"
    created = client.post(
        "/api/auth/register",
        json={"email": email, "name": "Resend Test", "password": password},
    )
    assert created.status_code == 201

    pending = client.post("/api/auth/resend-verification", json={"email": email})
    unknown = client.post(
        "/api/auth/resend-verification", json={"email": "missing@example.com"}
    )
    assert pending.status_code == unknown.status_code == 200
    assert pending.json() == unknown.json()


def test_existing_unverified_student_session_cannot_bypass_verification(client):
    from .conftest import ensure_approved_student_domain

    ensure_approved_student_domain(client.app)
    email = "legacy-session@example.com"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "name": "Legacy Session", "password": "a-long-password-1"},
    )
    assert response.status_code == 201
    # Existing cookies from pre-enforcement deployments must not confer access.
    from app.db import new_session
    from app.models import AuthSession, User, utcnow
    from app.security import token_hash
    from datetime import timedelta

    with new_session() as session:
        user = session.query(User).filter_by(email=email).one()
        legacy_token = "legacy-session-token-for-test-only"
        session.add(
            AuthSession(
                user_id=user.id,
                token_hash=token_hash(legacy_token),
                csrf_token="legacy-csrf-token",
                expires_at=utcnow() + timedelta(hours=1),
            )
        )
        session.commit()
    client.http.cookies.set("pp_session", legacy_token)
    blocked = client.get("/api/auth/me")
    assert blocked.status_code == 403
