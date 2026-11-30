"""Integration test setup: a real PostgreSQL database (created per test run),
real migrations and the real ZK worker - nothing is mocked."""

import json
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]


def _base_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if url:
        return url
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("Set TEST_DATABASE_URL or DATABASE_URL (or create .env) to run the tests")


_BASE_URL = make_url(_base_database_url())
_TEST_DB = f"proofpass_test_{uuid.uuid4().hex[:10]}"

# Must be set before the app (and its cached settings) is imported.
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = _BASE_URL.set(database=_TEST_DB).render_as_string(hide_password=False)
os.environ["SECRET_KEY"] = secrets.token_hex(32)
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["PUBLIC_ORIGIN"] = "http://testserver"
os.environ["MAIL_BACKEND"] = "memory"


@pytest.fixture(scope="session", autouse=True)
def database():
    admin = create_engine(_BASE_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{_TEST_DB}"'))
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                str(ROOT / "database/alembic.ini"),
                "upgrade",
                "head",
            ],
            check=True,
            cwd=ROOT / "backend",
            env=os.environ.copy(),
        )
        yield
    finally:
        from app.db import get_engine
        from app.zk import get_zk

        get_zk().close()
        get_engine().dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{_TEST_DB}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture(scope="session")
def app(database):
    from app.main import app as application

    return application


_TEST_DOMAIN_APPS: set[int] = set()


def ensure_approved_student_domain(app) -> None:
    """Provision one approved example.com college only inside the disposable test DB."""
    app_key = id(app)
    if app_key in _TEST_DOMAIN_APPS:
        return

    from sqlalchemy import select

    from app.db import new_session
    from app.models import CollegeEmailDomain, Issuer

    with new_session() as session:
        existing = session.scalar(
            select(CollegeEmailDomain).where(CollegeEmailDomain.domain == "example.com")
        )
        if existing is not None and existing.status == "APPROVED" and existing.issuer.status == "APPROVED":
            _TEST_DOMAIN_APPS.add(app_key)
            return

    # Use the real registration route, then explicitly seed approval in the isolated test DB.
    college = register_college(app, email="registrar@example.com")
    issuer_id = college.get("/api/issuer").json()["issuer"]["id"]
    with new_session() as session:
        issuer = session.get(Issuer, issuer_id)
        domain = session.scalar(
            select(CollegeEmailDomain).where(CollegeEmailDomain.domain == "example.com")
        )
        assert issuer is not None and domain is not None
        issuer.status = "APPROVED"
        domain.status = "APPROVED"
        session.commit()
    _TEST_DOMAIN_APPS.add(app_key)


class Client:
    """TestClient wrapper that remembers the CSRF token like the frontend does."""

    def __init__(self, app):
        from fastapi.testclient import TestClient

        self.app = app
        self.http = TestClient(app)
        self.csrf: str | None = None

    def request(self, method: str, url: str, **kwargs):
        headers = kwargs.pop("headers", {})
        if self.csrf and "x-csrf-token" not in headers:
            headers["x-csrf-token"] = self.csrf
        return self.http.request(method, url, headers=headers, **kwargs)

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def put(self, url, **kw):
        return self.request("PUT", url, **kw)

    def patch(self, url, **kw):
        return self.request("PATCH", url, **kw)

    def delete(self, url, **kw):
        return self.request("DELETE", url, **kw)

    def register(
        self,
        name: str = "Test User",
        password: str | None = None,
        role: str = "student",
        verify: bool = True,
    ):
        ensure_approved_student_domain(self.app)
        self.email = f"{uuid.uuid4().hex[:12]}@example.com"
        self.password = password or secrets.token_urlsafe(12)
        res = self.post(
            "/api/auth/register",
            json={"email": self.email, "name": name, "password": self.password, "role": role},
        )
        assert res.status_code == 201, res.text
        assert res.json()["registered"] is True
        self.user = {"email": self.email, "email_verified": False}
        if verify:
            verify_email(self)
        return self


@pytest.fixture
def client(app):
    return Client(app)


@pytest.fixture
def make_user(app):
    def _make(name: str = "Test User", role: str = "student") -> Client:
        if role == "merchant":  # reviewed registration; left PENDING_VERIFICATION
            return register_merchant(app, business_name=name)
        return Client(app).register(name, role=role)

    return _make


def merchant_form(**overrides) -> dict:
    form = {
        "business_name": "Test Merchant",
        "description": "Sells things to students",
        "website": "https://shop.example.com",
        "category": "Retail",
        "owner_name": "Merchant Owner",
        "email": f"{uuid.uuid4().hex[:12]}@example.com",
        "password": secrets.token_urlsafe(12),
    }
    form.update(overrides)
    return form


def register_merchant(app, **overrides) -> Client:
    form = merchant_form(**overrides)
    client = Client(app)
    res = client.post("/api/merchants/register", json=form)
    assert res.status_code == 201, res.text
    client.csrf = res.json()["csrf_token"]
    client.user = res.json()["user"]
    client.email, client.password = form["email"], form["password"]
    client.merchant = client.get("/api/merchants/me").json()["merchant"]
    return client


@pytest.fixture
def make_merchant(app, make_admin):
    """A merchant client; approved by an administrator unless approve=False."""

    def _make(name: str = "Test Merchant", approve: bool = True, **overrides) -> Client:
        merchant = register_merchant(app, business_name=name, **overrides)
        if approve:
            res = make_admin().post(f"/api/admin/merchants/{merchant.merchant['id']}/approve")
            assert res.status_code == 200, res.text
            merchant.merchant = merchant.get("/api/merchants/me").json()["merchant"]
        return merchant

    return _make


PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def college_form(**overrides) -> dict:
    form = {
        "college_name": f"Test College {uuid.uuid4().hex[:6]}",
        # Each test college owns a distinct pending domain; domain ownership is
        # globally unique by design.
        "email": f"registrar@{uuid.uuid4().hex[:12]}.college.example.edu",
        "website": "https://college.example.edu",
        "address": "1 University Road, Chennai, Tamil Nadu",
        "college_type": "Autonomous College",
        "affiliation": "University of Madras",
        "accreditation": "NAAC A+",
        "admin_name": "Dr. Registrar",
        "admin_designation": "Registrar",
        "contact_number": "+91 98765 43210",
        "password": secrets.token_urlsafe(12),
    }
    form.update(overrides)
    return form


def register_college(app, **overrides) -> Client:
    """Registers a college (status PENDING_VERIFICATION) and returns its client."""
    client = Client(app)
    form = college_form(**overrides)
    res = client.http.post(
        "/api/colleges/register",
        data=form,
        files=[("documents", ("accreditation.pdf", PDF_BYTES, "application/pdf"))],
    )
    assert res.status_code == 201, res.text
    client.csrf = res.json()["csrf_token"]
    client.email, client.password, client.user = form["email"], form["password"], res.json()["user"]
    client.registration = form
    return client


ADMIN_PASSWORD = "correct-horse-battery-staple-9"


@pytest.fixture(scope="session")
def admin_account(database):
    """One provisioned administrator (created the way production does it: via the CLI code)."""
    from app.cli import create_admin

    email = f"admin-{uuid.uuid4().hex[:8]}@proofpass.example"
    create_admin(email, "Platform Admin", ADMIN_PASSWORD)
    return email


@pytest.fixture
def make_admin(app, admin_account):
    def _make() -> Client:
        client = Client(app)
        res = client.post(
            "/api/auth/login", json={"email": admin_account, "password": ADMIN_PASSWORD}
        )
        assert res.status_code == 200, res.text
        client.csrf = res.json()["csrf_token"]
        client.user = res.json()["user"]
        return client

    return _make


@pytest.fixture
def make_college(app, make_admin):
    """A college client; approved by an administrator unless approve=False."""

    def _make(approve: bool = True, **overrides) -> Client:
        college = register_college(app, **overrides)
        info = college.get("/api/issuer").json()["issuer"]
        college.issuer = info
        if approve:
            res = make_admin().post(f"/api/admin/colleges/{info['id']}/approve")
            assert res.status_code == 200, res.text
        return college

    return _make


FAKE_VAULT = {
    "salt": "c2FsdHNhbHRzYWx0c2FsdA==",
    "iv": "aXZpdml2aXZpdml2",
    "ciphertext": "Y2lwaGVydGV4dGNpcGhlcnRleHQ=",
}


def mail_token(email: str, subject_part: str) -> str:
    """The token from the newest message to `email` whose subject contains `subject_part`
    (what the student would click)."""
    import re

    from app.mailer import get_mailer

    for message in reversed(get_mailer().to(email)):
        if subject_part in message.subject:
            match = re.search(r"#t=([A-Za-z0-9_-]+)", message.body)
            assert match, message.body
            return match.group(1)
    raise AssertionError(f"no '{subject_part}' email for {email}")


def verify_email(client: Client) -> None:
    res = client.post(
        "/api/auth/verify-email", json={"token": mail_token(client.email, "Verify your")}
    )
    assert res.status_code == 200, res.text
    client.user["email_verified"] = True
    if client.http.cookies.get("pp_session") is None:
        login = client.post(
            "/api/auth/login", json={"email": client.email, "password": client.password}
        )
        assert login.status_code == 200, login.text
        client.csrf = login.json()["csrf_token"]
        client.user = login.json()["user"]


class Holder:
    """A user with a wallet identity whose secret lives only in the test."""

    def __init__(self, client: Client, zk, verified: bool = True):
        self.client = client
        if verified and not client.user.get("email_verified", False):
            verify_email(client)
        self.secret = str(secrets.randbits(248))
        commitment = zk.poseidon([self.secret])
        res = client.put(
            "/api/wallet/identity", json={"commitment": commitment, "vault": FAKE_VAULT}
        )
        assert res.status_code == 200, res.text


@pytest.fixture
def zk(app):
    from app.zk import get_zk

    return get_zk()


@pytest.fixture
def make_holder(make_user, zk):
    def _make(name: str = "Holder") -> Holder:
        return Holder(make_user(name), zk)

    return _make


AGE_FIELDS = [
    {"name": "date_of_birth", "label": "Date of birth", "type": "date"},
    {"name": "country", "label": "Country", "type": "string"},
    {"name": "tier", "label": "Tier", "type": "number"},
    {"name": "verified", "label": "Verified", "type": "boolean"},
]


@pytest.fixture
def issuer_setup(make_college):
    """An approved college with one schema covering every field type."""
    issuer = make_college()
    res = issuer.post("/api/issuer/schemas", json={"name": "Identity", "fields": AGE_FIELDS})
    assert res.status_code == 201, res.text
    return issuer, issuer.issuer, res.json()["schema"]


DEFAULT_ATTRS = {"date_of_birth": "1990-05-17", "country": "IN", "tier": 3, "verified": True}


def issue(issuer: Client, schema: dict, holder: Holder, attributes=None, **extra) -> dict:
    res = issuer.post(
        "/api/issuer/credentials",
        json={
            "schema_id": schema["id"],
            "recipient_email": holder.client.email,
            "attributes": attributes or DEFAULT_ATTRS,
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    token = mail_token(holder.client.email, "issued you")
    claimed = holder.client.post("/api/wallet/offers/claim", json={"token": token})
    assert claimed.status_code == 201, claimed.text
    return claimed.json()["credential"]


def prove(holder: Holder, credential: dict, challenge: dict, leaves: list[str], overrides=None):
    job = {
        "credential": credential,
        "holderSecret": holder.secret,
        "challenge": challenge,
        "leaves": leaves,
        "wasm": str(ROOT / "build/proofpass.wasm"),
        "zkey": str(ROOT / "build/proofpass.zkey"),
        "overrides": overrides or {},
    }
    helper = ROOT / "tests/helpers/prove.mjs"
    if not helper.is_file():
        raise RuntimeError(f"ZK test helper is missing: {helper}")
    out = subprocess.run(
        ["node", str(helper)],
        input=json.dumps(job),
        capture_output=True,
        check=False,
        cwd=ROOT,
        timeout=120,
        text=True,
    )
    if out.returncode != 0:
        detail = (out.stderr or out.stdout or "no Node diagnostic output").strip()
        raise RuntimeError(f"ZK proof helper exited with {out.returncode}: {detail}")
    try:
        result = json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ZK proof helper returned invalid JSON: {out.stdout[:500]}") from exc
    return result
