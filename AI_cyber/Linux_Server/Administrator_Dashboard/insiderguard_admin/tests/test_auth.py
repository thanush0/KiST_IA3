from conftest import PW


def test_login_ok_and_me(client, H):
    r = client.get("/auth/me", headers=H["super"])
    assert r.status_code == 200 and r.json()["role"] == "Super Administrator"


def test_invalid_login(client):
    r = client.post("/auth/login", json={"email": "super@lab.org", "password": "wrong"})
    assert r.status_code == 401


def test_unauthenticated_rejected(client):
    assert client.get("/overview").status_code == 401
    assert client.get("/alerts", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_logout_revokes_token(client):
    t = client.post("/auth/login", json={"email": "auditor@lab.org", "password": PW}).json()["access_token"]
    h = {"Authorization": "Bearer " + t}
    assert client.post("/auth/logout", headers=h).status_code == 200
    assert client.get("/auth/me", headers=h).status_code == 401


def test_expired_token(client, monkeypatch):
    import jwt, datetime as dt
    from config import get_settings
    t = jwt.encode({"sub": "1", "jti": "x", "exp": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)}, get_settings().secret_key, algorithm="HS256")
    r = client.get("/auth/me", headers={"Authorization": "Bearer " + t})
    assert r.status_code == 401 and "expired" in r.json()["error"].lower()


def test_rate_limit_and_failed_login_audited(client, H):
    for _ in range(5):
        client.post("/auth/login", json={"email": "ghost@lab.org", "password": "x"})
    assert client.post("/auth/login", json={"email": "ghost@lab.org", "password": "x"}).status_code == 429
    logs = client.get("/audit-logs", params={"action": "login"}, headers=H["auditor"]).json()
    assert any(i["result"] in ("failed", "rate_limited") for i in logs["items"])


def test_password_not_stored_plaintext():
    from database.connection import SessionLocal
    from database.models import Administrator
    with SessionLocal() as db:
        a = db.query(Administrator).first()
        assert PW not in a.password_hash and a.password_hash.startswith("$argon2")
