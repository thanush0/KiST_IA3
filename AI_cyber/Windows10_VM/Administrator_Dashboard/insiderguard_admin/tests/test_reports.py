import json
from datetime import date, timedelta


def _gen(client, H, rtype, fmt, who="analyst"):
    return client.post("/reports/generate", json={"report_type": rtype, "format": fmt, "start": str(date.today() - timedelta(days=30)), "end": str(date.today() + timedelta(days=1))}, headers=H[who])


def test_all_types_all_formats(client, H):
    for t in ("daily_security", "weekly_security", "monthly_security", "suspicious_activity", "computer_activity", "user_activity", "alert_investigation", "model_performance"):
        for f in ("csv", "json", "pdf"):
            r = _gen(client, H, t, f)
            assert r.status_code == 200, (t, f, r.text)
    assert _gen(client, H, "alert_investigation", "pdf").content.startswith(b"%PDF")


def test_json_contents(client, H):
    d = json.loads(_gen(client, H, "alert_investigation", "json").content)
    assert d["title"] == "Alert Investigation Report" and d["tables"]["alerts"]


def test_csv_formula_injection_neutralised():
    from utils.export import to_csv
    out = to_csv({"title": "t", "generated_at": "", "start": "", "end": "", "generated_by": "x", "summary": {}, "tables": {"t": [{"a": "=cmd()"}]}}).decode()
    assert "'=cmd()" in out


def test_report_requires_auth_and_valid_range(client, H):
    assert client.post("/reports/generate", json={"report_type": "daily_security", "format": "csv", "start": "2024-01-01", "end": "2024-01-02"}).status_code == 401
    r = client.post("/reports/generate", json={"report_type": "daily_security", "format": "csv", "start": "2024-02-01", "end": "2024-01-01"}, headers=H["analyst"])
    assert r.status_code == 422


def test_export_is_audited(client, H):
    logs = client.get("/audit-logs", params={"action": "report_export"}, headers=H["auditor"]).json()
    assert logs["total"] > 0
