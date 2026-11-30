"""Platform-admin account suspension and reactivation regression tests."""

from .conftest import Client


def test_admin_can_suspend_and_reactivate_user(app, make_admin, make_user):
    target = make_user("Target Student")
    admin = make_admin()
    user_id = target.user["id"]

    suspended = admin.post(
        f"/api/admin/users/{user_id}/suspend", json={"reason": "Policy violation"}
    )
    assert suspended.status_code == 204, suspended.text

    # Existing session is rejected and a fresh login cannot bypass suspension.
    assert target.get("/api/auth/me").status_code == 401
    assert Client(app).post(
        "/api/auth/login", json={"email": target.email, "password": target.password}
    ).status_code == 403

    listed = admin.get("/api/admin/users", params={"suspended": "true"})
    assert listed.status_code == 200
    row = next(user for user in listed.json()["users"] if user["id"] == user_id)
    assert row["suspended_reason"] == "Policy violation"
    assert row["suspended_at"] is not None

    reactivated = admin.post(
        f"/api/admin/users/{user_id}/reactivate", json={"reason": "Appeal accepted"}
    )
    assert reactivated.status_code == 204, reactivated.text

    login = Client(app).post(
        "/api/auth/login", json={"email": target.email, "password": target.password}
    )
    assert login.status_code == 200, login.text


def test_admin_cannot_suspend_an_administrator(make_admin):
    admin = make_admin()
    response = admin.post(
        f"/api/admin/users/{admin.user['id']}/suspend", json={"reason": "test"}
    )
    assert response.status_code == 400


def test_admin_settings_cannot_be_read_or_used_for_privilege_escalation(client):
    assert client.get("/api/admin/settings").status_code == 404
    assert client.post(
        "/api/admin/settings", json={"role": "admin", "email_verified": True}
    ).status_code == 404


def test_admin_can_safely_associate_unlinked_legacy_student(app, make_admin):
    from app.db import new_session
    from app.models import User, utcnow
    from app.security import hash_password

    from .conftest import register_college

    college = register_college(app, email="registrar@legacy.example.edu")
    admin = make_admin()
    issuer_view = college.get("/api/issuer").json()["issuer"]
    issuer_id = issuer_view["id"]
    domain = next(
        item
        for item in admin.get("/api/admin/college-domains?status=PENDING").json()["domains"]
        if item["domain"] == "legacy.example.edu"
    )
    assert admin.post(f"/api/admin/college-domains/{domain['id']}/approve", json={}).status_code == 200
    assert admin.post(f"/api/admin/colleges/{issuer_id}/approve").status_code == 200

    with new_session() as db:
        student = User(
            email="legacy.student@legacy.example.edu",
            name="Legacy Student",
            role="student",
            password_hash=hash_password("legacy-test-password"),
            email_verified_at=utcnow(),
        )
        db.add(student)
        db.commit()
        student_id = str(student.id)

        mismatched = User(
            email="other.student@different.example.edu",
            name="Other Student",
            role="student",
            password_hash=hash_password("legacy-test-password"),
        )
        db.add(mismatched)
        db.commit()
        mismatched_id = str(mismatched.id)

    linked = admin.post(
        f"/api/admin/users/{student_id}/college-association",
        json={"issuer_id": issuer_id, "reason": "Verified legacy student record"},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["user"]["issuer_id"] == issuer_id
    assert linked.json()["user"]["college"]["name"] == issuer_view["name"]
    logged_in = Client(app).post(
        "/api/auth/login",
        json={"email": "legacy.student@legacy.example.edu", "password": "legacy-test-password"},
    )
    assert logged_in.status_code == 200, logged_in.text

    wrong_college = admin.post(
        f"/api/admin/users/{mismatched_id}/college-association",
        json={"issuer_id": issuer_id},
    )
    assert wrong_college.status_code == 409

    audit = admin.get("/api/admin/audit-log").json()["entries"]
    assert any(
        item["action"] == "user.college_associated" and item["target_id"] == student_id
        for item in audit
    )
