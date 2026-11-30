"""College email-domain requests are administered separately from issuer approval."""

from .conftest import Client, PDF_BYTES, college_form, mail_token, register_college
from app.domains import normalize_domain


def test_domain_is_normalized_and_listed_for_admin(app, make_admin):
    college = register_college(app, email="Registrar@Example.EDU")
    admin = make_admin()
    domain = next(
        item
        for item in admin.get("/api/admin/college-domains?status=PENDING").json()["domains"]
        if item["domain"] == "example.edu"
    )
    assert domain["domain"] == "example.edu"
    assert domain["status"] == "PENDING"
    issuer_view = college.get("/api/issuer").json()["issuer"]
    assert domain["college"]["id"] == issuer_view["id"]
    assert issuer_view["email_domains"] == [
        {
            "id": domain["id"],
            "domain": "example.edu",
            "status": "PENDING",
            "status_reason": None,
            "created_at": issuer_view["email_domains"][0]["created_at"],
            "reviewed_at": None,
        }
    ]
    assert normalize_domain("  EXAMPLE.EDU. ") == "example.edu"


def test_admin_domain_search_and_pagination_report_filtered_total(app, make_admin):
    register_college(app, email="registrar@first.pagination.example.edu")
    register_college(app, email="registrar@second.pagination.example.edu")
    admin = make_admin()

    first_page = admin.get(
        "/api/admin/college-domains",
        params={"q": "pagination.example.edu", "limit": 1, "offset": 0},
    )
    second_page = admin.get(
        "/api/admin/college-domains",
        params={"q": "pagination.example.edu", "limit": 1, "offset": 1},
    )

    assert first_page.status_code == second_page.status_code == 200
    assert first_page.json()["total"] == second_page.json()["total"] == 2
    assert len(first_page.json()["domains"]) == len(second_page.json()["domains"]) == 1
    assert first_page.json()["domains"][0]["id"] != second_page.json()["domains"][0]["id"]


def test_domain_validator_rejects_non_domains():
    invalid = (
        "https://college.edu",
        "college.edu/path",
        "person@college.edu",
        "localhost",
        "-bad.edu",
        "bad_.edu",
    )
    for value in invalid:
        try:
            normalize_domain(value)
        except ValueError:
            continue
        raise AssertionError(f"accepted malformed domain: {value}")


def test_duplicate_college_domain_is_rejected(app):
    register_college(app, email="first@shared.example.edu")
    duplicate = Client(app).http.post(
        "/api/colleges/register",
        data=college_form(email="other@shared.example.edu"),
        files=[("documents", ("proof.pdf", PDF_BYTES, "application/pdf"))],
    )
    assert duplicate.status_code == 409


def test_only_admin_can_review_domain_and_transitions_are_one_way(app, make_admin):
    college = register_college(app, email="registrar@review.example.edu")
    admin = make_admin()
    domain = next(
        item for item in admin.get("/api/admin/college-domains").json()["domains"]
        if item["domain"] == "review.example.edu"
    )

    anonymous = Client(app).http.post(f"/api/admin/college-domains/{domain['id']}/approve", json={})
    assert anonymous.status_code == 401

    forbidden = college.post(f"/api/admin/college-domains/{domain['id']}/approve", json={})
    assert forbidden.status_code == 403

    approved = admin.post(f"/api/admin/college-domains/{domain['id']}/approve", json={})
    assert approved.status_code == 200
    assert approved.json()["domain"]["status"] == "APPROVED"
    audit = admin.get("/api/admin/audit-log").json()["entries"]
    entry = next(item for item in audit if item["target_id"] == domain["id"])
    assert entry["action"] == "college_domain.approve"
    assert entry["admin"] == "Platform Admin"
    retry = admin.post(
        f"/api/admin/college-domains/{domain['id']}/reject", json={"reason": "late"}
    )
    assert retry.status_code == 409


def test_rejected_domain_requires_reason_and_cannot_be_approved_later(app, make_admin):
    register_college(app, email="registrar@rejected.example.edu")
    admin = make_admin()
    domain = next(
        item for item in admin.get("/api/admin/college-domains").json()["domains"]
        if item["domain"] == "rejected.example.edu"
    )
    missing_reason = admin.post(f"/api/admin/college-domains/{domain['id']}/reject", json={})
    assert missing_reason.status_code == 422
    rejected = admin.post(
        f"/api/admin/college-domains/{domain['id']}/reject",
        json={"reason": "Ownership evidence is insufficient"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["domain"]["status"] == "REJECTED"
    retry = admin.post(f"/api/admin/college-domains/{domain['id']}/approve", json={})
    assert retry.status_code == 409


def test_student_registration_requires_approved_domain_and_college_association(app, make_admin):
    college = register_college(app, email="registrar@students.approval.example.edu")
    issuer_id = college.get("/api/issuer").json()["issuer"]["id"]
    admin = make_admin()
    domain = next(
        item
        for item in admin.get("/api/admin/college-domains?status=PENDING").json()["domains"]
        if item["domain"] == "students.approval.example.edu"
    )

    student = Client(app)
    email = "student@students.approval.example.edu"
    password = "a-long-password-1"
    payload = {"email": email, "name": "Student Holder", "password": password}

    pending = student.post("/api/auth/register", json=payload)
    assert pending.status_code == 403
    assert "awaiting administrator approval" in pending.json()["detail"]

    approved_domain = admin.post(
        f"/api/admin/college-domains/{domain['id']}/approve", json={}
    )
    assert approved_domain.status_code == 200
    # A domain alone is insufficient: the owning college must also be approved.
    issuer_pending = student.post("/api/auth/register", json=payload)
    assert issuer_pending.status_code == 403
    assert "college is not approved" in issuer_pending.json()["detail"]

    approved_college = admin.post(f"/api/admin/colleges/{issuer_id}/approve")
    assert approved_college.status_code == 200
    created = student.post("/api/auth/register", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["registered"] is True
    assert created.json()["verification_sent"] is True
    assert student.http.cookies.get("pp_session") is None

    blocked_login = student.post("/api/auth/login", json={"email": email, "password": password})
    assert blocked_login.status_code == 403
    token = mail_token(email, "Verify your")
    verified = student.post("/api/auth/verify-email", json={"token": token})
    assert verified.status_code == 200
    assert student.http.cookies.get("pp_session") is None

    login = student.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    assert login.json()["user"]["issuer_id"] == issuer_id


def test_student_registration_rejects_rejected_domains(app, make_admin):
    register_college(app, email="registrar@students.rejected.example.edu")
    admin = make_admin()
    domain = next(
        item
        for item in admin.get("/api/admin/college-domains?status=PENDING").json()["domains"]
        if item["domain"] == "students.rejected.example.edu"
    )
    rejected = admin.post(
        f"/api/admin/college-domains/{domain['id']}/reject",
        json={"reason": "College ownership could not be confirmed"},
    )
    assert rejected.status_code == 200
    student = Client(app)
    res = student.post(
        "/api/auth/register",
        json={
            "email": "student@students.rejected.example.edu",
            "name": "Rejected Domain Student",
            "password": "a-long-password-1",
        },
    )
    assert res.status_code == 403
    assert "domain was rejected" in res.json()["detail"]
