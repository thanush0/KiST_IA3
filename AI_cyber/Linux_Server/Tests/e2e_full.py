"""End-to-end validation: Central Server (real uvicorn process) <- Lab Agent (real code) -> Administrator dashboard (real Streamlit pages, central mode).
Usage: e2e_full.py   (run with the admin venv python; run from the unified release development environment). All data synthetic, DBs are throw-away."""
import json, os, secrets, subprocess, sys, tempfile, time, pathlib, socket
import requests
W = pathlib.Path(__file__).resolve().parents[1]; SERVER, LAB, ADMIN = W/"Central_Server", W/"Lab_Agent/InsiderGuardAI", W/"Administrator_Dashboard/insiderguard_admin"
tmp = pathlib.Path(tempfile.mkdtemp(prefix="ig_e2e_")); PORT = 8102; URL = f"http://127.0.0.1:{PORT}"
PW = "E2e-" + secrets.token_urlsafe(12); ENROLL = secrets.token_urlsafe(24); results = []
def step(n, name, ok, detail=""):
    results.append((n, name, "PASS" if ok else "FAIL", detail)); print(f"[{'PASS' if ok else 'FAIL'}] {n:>2}. {name} {('- ' + detail) if detail else ''}", flush=True)
env_srv = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp}/central.db", "SECRET_KEY": secrets.token_urlsafe(48), "ADMIN_BOOTSTRAP_PASSWORD": PW, "AGENT_ENROLLMENT_SECRET": ENROLL, "CORS_ORIGINS": "http://127.0.0.1:8501"}
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)], cwd=SERVER, env=env_srv, stdout=open(tmp/"server.log", "w"), stderr=subprocess.STDOUT)
try:
    for _ in range(40):
        try: h = requests.get(URL + "/health", timeout=1).json(); break
        except Exception: time.sleep(0.5)
    step(1, "Central Server started, /health responds", h.get("status") in ("ok", "healthy"), json.dumps(h))
    unauth = requests.post(URL + "/api/v1/agents/register", json={"hostname": "x", "operating_system": "y"})
    step(2, "Enrollment without code is refused (secret enforced)", unauth.status_code == 403, f"HTTP {unauth.status_code}")
    env_ag = {**os.environ, "CENTRAL_SERVER_URL": URL, "QUEUE_DB_PATH": str(tmp/"agent/events.sqlite3"), "LOG_PATH": str(tmp/"agent/agent.log"), "ENROLLMENT_CODE": ENROLL, "USER_ID_SALT": secrets.token_hex(8), "AGENT_ID": "", "AGENT_TOKEN": ""}
    p = subprocess.run([sys.executable, "main.py", "--once"], cwd=LAB, env=env_ag, capture_output=True, text=True, timeout=120)
    creds = json.loads((tmp/"agent/agent_credentials.json").read_text()) if (tmp/"agent/agent_credentials.json").exists() else {}
    step(3, "Real agent enrolled; agent_id + token persisted (0600)", p.returncode == 0 and creds.get("agent_id", "").startswith("AG_") and oct((tmp/"agent/agent_credentials.json").stat().st_mode & 0o777) == "0o600", f"agent_id={creds.get('agent_id')}")
    import sqlite3
    q = sqlite3.connect(tmp/"agent/events.sqlite3"); st = dict(q.execute("select status,count(*) from events group by 1").fetchall())
    step(4, "Real collectors produced events; heartbeat + batch delivered and acknowledged (queue drained)", st.get("sent", 0) >= 4 and st.get("pending", 0) == 0, f"queue={st}")
    p2 = subprocess.run([sys.executable, str(W/"Tests/agent_synthetic.py"), str(LAB)], cwd=LAB, env=env_ag, capture_output=True, text=True, timeout=120)
    step(5, "Synthetic detection-condition event (6 failed logins) delivered via real Agent", "pending_after_delivery=0" in p2.stdout, p2.stdout.strip() or p2.stderr[-200:])
    r = requests.post(URL + "/api/v1/auth/login", json={"username": "admin", "password": PW}); tok = r.json().get("access_token"); H = {"Authorization": "Bearer " + tok}
    step(6, "Administrator authenticates against Central Server", r.status_code == 200 and bool(tok))
    ev = requests.get(URL + "/api/v1/activity?limit=100", headers=H).json()
    step(7, "Events stored in Central DB (no duplicates)", ev["total"] >= 6 and len({e["event_id"] for e in ev["items"]}) == len(ev["items"]), f"total={ev['total']} types={sorted({e['event_type'] for e in ev['items']})}")
    al = requests.get(URL + "/api/v1/alerts", headers=H).json()["items"]; a0 = next((a for a in al if a["user_id"] == "usr_synthetic01"), None)
    step(8, "Risk assessment + alert generated for the documented condition", bool(a0) and a0["severity"] == "MEDIUM", json.dumps({k: a0[k] for k in ("alert_id", "severity", "risk_score", "reason")}) if a0 else "no alert")
    # ---- dashboard (real Streamlit pages) in central mode
    sys.path.insert(0, str(ADMIN)); os.chdir(ADMIN); os.environ.update(IG_BACKEND_MODE="central", IG_API_URL=URL, IG_SECRET_KEY="x" * 48)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ADMIN/"app.py"), default_timeout=60).run(); at.text_input[0].set_value("admin"); at.text_input[1].set_value(PW); at.button[0].click().run()
    sess = {k: at.session_state[k] for k in ("token", "user", "permissions", "expires_at")} if "token" in at.session_state else {}
    step(9, "Dashboard login through real UI form in central mode", bool(sess) and not at.exception and not at.error, f"errors={[e.value for e in at.error]}")
    def page(name, setup=None, **ss):
        t = AppTest.from_file(str(ADMIN/"pages"/name), default_timeout=60)
        for k, v in {**sess, **ss}.items(): t.session_state[k] = v
        t.run()
        if setup: setup(t); t.run()
        return t
    t = page("01_Overview.py"); body = " ".join(str(x.value) for x in t.metric) + str(t.dataframe)
    k = {m.label: m.value for m in t.metric}
    step(10, "Overview shows real counts (computers/events/alerts)", not t.exception and k.get("Lab computers") == "1" and int(k.get("Activity events", 0)) >= 6 and int(k.get("Unresolved alerts", 0)) >= 1, str(k))
    t = page("02_Lab_Computers.py"); df = t.dataframe[0].value if t.dataframe else None
    host = socket.gethostname()
    step(11, "Registered computer appears in Lab Computers", not t.exception and df is not None and host in set(df["hostname"]), f"rows={0 if df is None else len(df)} status={None if df is None else list(df['connection_status'])}")
    t = page("04_Activity_Monitoring.py"); df = t.dataframe[0].value if t.dataframe else None
    step(12, "Activity records appear in Activity Monitoring", not t.exception and df is not None and len(df) >= 6, f"rows={0 if df is None else len(df)}")
    t = page("05_Threat_Detection.py"); df = t.dataframe[0].value if t.dataframe else None
    step(13, "Threat Detection lists stored predictions", not t.exception and df is not None and (df["risk_level"] == "MEDIUM").any(), f"rows={0 if df is None else len(df)}")
    t = page("06_Security_Alerts.py"); df = t.dataframe[0].value if t.dataframe else None
    step(14, "Security Alerts page shows the alert", not t.exception and df is not None and a0["alert_id"] in set(df["alert_id"]), "")
    # ---- alert update + note through the dashboard's own service layer (same code path as the page form)
    import services.api_client as api, services.alert_service as asvc
    import streamlit as st
    class S(dict): __getattr__ = dict.get
    st.session_state.update(sess)
    asvc.update(a0["alert_id"], status="investigating", resolution_reason=None, assigned_to="admin"); asvc.add_note(a0["alert_id"], "E2E: reviewed with PI; synthetic test event.")
    d = requests.get(URL + f"/api/v1/alerts/{a0['alert_id']}", headers=H).json()
    step(15, "Alert status + assignment + investigation note persisted in Central DB", d["status"] == "INVESTIGATING" and d["assigned_analyst"] == "admin" and len(d["notes"]) == 1, f"status={d['status']} notes={len(d['notes'])}")
    t = page("06_Security_Alerts.py"); aa = {m.label: m.value for m in t.metric}
    step(16, "Dashboard re-reads and displays updated status", not t.exception and aa.get("Status") == "INVESTIGATING", str(aa))
    rep, mime = asvc.api.download("/reports/generate", json={"report_type": "security_summary", "format": "csv", "start": time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400)), "end": time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400))})
    txt = rep.decode()
    step(17, "Report generated from stored data and contains the alert", a0["alert_id"] in txt and "security" in txt.lower(), f"{len(rep)} bytes {mime}")
    pdf, m2 = asvc.api.download("/reports/generate", json={"report_type": "alerts", "format": "pdf", "start": None, "end": None})
    step(18, "PDF report renders", pdf[:4] == b"%PDF", f"{len(pdf)} bytes")
    t = page("11_Audit_Logs.py"); df = t.dataframe[0].value if t.dataframe else None
    acts = set(df["action"]) if df is not None else set()
    need = {"ADMIN_LOGIN", "UPDATE_ALERT", "ADD_ALERT_NOTE", "REPORT_SUMMARY", "REPORT_EXPORT", "REGISTER"}
    step(19, "Admin actions visible in Audit Logs page", not t.exception and need <= acts, f"missing={sorted(need - acts)}")
    for nm, label in [("03_User_Management.py", "User Management"), ("08_Model_Performance.py", "Model Performance"), ("07_Behaviour_Analysis.py", "Behaviour Analysis"), ("09_Reports.py", "Reports"), ("10_System_Configuration.py", "System Configuration")]:
        t = page(nm); step(20, f"{label} renders in central mode without exception", not t.exception, "; ".join(x.value[:90] for x in list(t.info)[:1]))
    # ---- failure handling
    st.session_state["token"] = "invalid.token"
    try: api.get("/overview"); step(21, "Invalid token handling", False)
    except api.APIError as e: step(21, "Invalid/expired token -> 401, session cleared", e.status == 401 and "token" not in st.session_state, str(e))
    os.environ["IG_API_URL"] = "http://127.0.0.1:1"
    try: api.get("/health"); step(22, "Central unreachable handling", False)
    except api.APIError as e: step(22, "Central Server unreachable -> friendly error (no crash)", "Cannot reach" in str(e))
    os.environ["IG_API_URL"] = URL
    rv = requests.patch(URL + f"/api/v1/agents/{creds['agent_id']}/status", headers=H, json={"status": "REVOKED"})
    p3 = subprocess.run([sys.executable, str(W/"Tests/agent_synthetic.py"), str(LAB)], cwd=LAB, env=env_ag, capture_output=True, text=True, timeout=120)
    qq = sqlite3.connect(tmp/"agent/events.sqlite3"); pend = qq.execute("select count(*) from events where status='pending'").fetchone()[0]
    step(23, "Revoked agent: uploads refused, events stay queued (no loss, no crash)", rv.status_code == 200 and pend >= 1, f"pending={pend}")
    srv.terminate(); srv.wait(10)
    p4 = subprocess.run([sys.executable, "main.py", "--once"], cwd=LAB, env=env_ag, capture_output=True, text=True, timeout=120)
    step(24, "Server down: agent collects and buffers locally, exits cleanly", p4.returncode == 0, f"rc={p4.returncode}")
finally:
    if srv.poll() is None: srv.terminate()
    (W/"Tests/e2e_results_current.json").write_text(json.dumps([dict(zip(("step", "name", "result", "detail"), r)) for r in results], indent=1))
    print(f"\nSUMMARY: {sum(r[2]=='PASS' for r in results)} PASS / {sum(r[2]=='FAIL' for r in results)} FAIL of {len(results)}   (server log: {tmp/'server.log'})")
