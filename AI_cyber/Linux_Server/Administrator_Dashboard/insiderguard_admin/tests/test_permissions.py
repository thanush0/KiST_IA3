def test_auditor_cannot_manage(client, H):
    assert client.post("/computers", json={"computer_id": "PC-X1", "hostname": "x"}, headers=H["auditor"]).status_code == 403
    assert client.patch("/system/config", json={"values": {"dashboard_refresh_seconds": 20}}, headers=H["auditor"]).status_code == 403


def test_analyst_cannot_register_computer_or_see_audit(client, H):
    assert client.post("/computers", json={"computer_id": "PC-X2", "hostname": "x"}, headers=H["analyst"]).status_code == 403
    assert client.get("/audit-logs", headers=H["analyst"]).status_code == 403


def test_only_super_changes_config(client, H):
    assert client.patch("/system/config", json={"values": {"dashboard_refresh_seconds": 20}}, headers=H["secadmin"]).status_code == 403
    assert client.patch("/system/config", json={"values": {"dashboard_refresh_seconds": 20}}, headers=H["super"]).status_code == 200


def test_audit_log_is_immutable():
    import pytest
    from database.connection import SessionLocal
    from database.models import AuditLog
    with SessionLocal() as db:
        row = db.query(AuditLog).first(); row.result = "tampered"
        with pytest.raises(RuntimeError): db.commit()
        db.rollback()
        db.delete(row)
        with pytest.raises(RuntimeError): db.commit()
        db.rollback()
