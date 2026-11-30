#!/usr/bin/env python3
"""Offline-friendly API smoke test: real Central Server + real Lab Agent, synthetic/test data only."""
from pathlib import Path
import json, os, secrets, sqlite3, subprocess, sys, tempfile, time
import requests

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "Central_Server"
LAB = ROOT / "Lab_Agent" / "InsiderGuardAI"
TMP = Path(tempfile.mkdtemp(prefix="ig_api_smoke_"))
PORT = 8127
BASE = f"http://127.0.0.1:{PORT}"
PASSWORD = "Smoke-" + secrets.token_urlsafe(14)
ENROLL = secrets.token_urlsafe(24)
results=[]
def check(name, ok, detail=""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)

env_server = {**os.environ,
    "DATABASE_URL": f"sqlite:///{TMP / 'central.db'}",
    "SECRET_KEY": secrets.token_urlsafe(48),
    "ADMIN_BOOTSTRAP_USERNAME": "admin",
    "ADMIN_BOOTSTRAP_PASSWORD": PASSWORD,
    "AGENT_ENROLLMENT_SECRET": ENROLL,
    "CORS_ORIGINS": "http://127.0.0.1:8501"}
log=(TMP/"server.log").open("w")
proc=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(PORT)],cwd=SERVER,env=env_server,stdout=log,stderr=subprocess.STDOUT)
try:
    health=None
    for _ in range(50):
        try:
            health=requests.get(BASE+"/health",timeout=1).json(); break
        except Exception: time.sleep(.3)
    check("Central Server starts and health endpoint responds", bool(health and health.get("status")=="ok"), health)
    no_code=requests.post(BASE+"/api/v1/agents/register",json={"hostname":"smoke","operating_system":"test","agent_version":"1.0.0"},timeout=5)
    check("Enrollment without code is rejected",no_code.status_code==403,f"HTTP {no_code.status_code}")
    env_agent={**os.environ,
        "CENTRAL_SERVER_URL":BASE,
        "ENROLLMENT_CODE":ENROLL,
        "USER_ID_SALT":secrets.token_hex(32),
        "QUEUE_DB_PATH":str(TMP/"agent"/"events.sqlite3"),
        "LOG_PATH":str(TMP/"agent"/"agent.log"),
        "AGENT_ID":"", "AGENT_TOKEN":"", "FILE_MONITOR_ENABLED":"false"}
    run=subprocess.run([sys.executable,"main.py","--once"],cwd=LAB,env=env_agent,capture_output=True,text=True,timeout=90)
    cred_path=TMP/"agent"/"agent_credentials.json"
    creds=json.loads(cred_path.read_text()) if cred_path.exists() else {}
    check("Real Lab Agent enrolls and stores credentials",run.returncode==0 and bool(creds.get("agent_id")) and bool(creds.get("token")),run.stderr[-300:] or run.stdout[-300:])
    if cred_path.exists():
        mode=oct(cred_path.stat().st_mode & 0o777)
        check("Agent credentials file permissions are restrictive",mode=="0o600",mode)
    db=sqlite3.connect(TMP/"agent"/"events.sqlite3")
    states=dict(db.execute("select status,count(*) from events group by status").fetchall())
    check("Agent collected and delivered telemetry; queue drained",states.get("sent",0)>=1 and states.get("pending",0)==0,states)
    login=requests.post(BASE+"/api/v1/auth/login",json={"username":"admin","password":PASSWORD},timeout=5)
    token=login.json().get("access_token") if login.ok else None
    check("Administrator can authenticate",login.status_code==200 and bool(token),f"HTTP {login.status_code}")
    headers={"Authorization":"Bearer "+token} if token else {}
    agents=requests.get(BASE+"/api/v1/agents",headers=headers,timeout=5) if token else None
    check("Central Server lists the enrolled agent",bool(agents and agents.ok and agents.json().get("total",0)>=1),agents.text[:200] if agents else "no admin token")
    activity=requests.get(BASE+"/api/v1/activity?limit=100",headers=headers,timeout=5) if token else None
    check("Central Server persists agent activity",bool(activity and activity.ok and activity.json().get("total",0)>=1),activity.text[:200] if activity else "no admin token")
    bad=requests.post(BASE+"/api/v1/agents/heartbeat",headers={"Authorization":"Bearer invalid-token"},json={},timeout=5)
    check("Invalid agent token is rejected",bad.status_code==401,f"HTTP {bad.status_code}")
finally:
    proc.terminate()
    try: proc.wait(timeout=10)
    except subprocess.TimeoutExpired: proc.kill()
    log.close()
passed=sum(ok for _,ok,_ in results)
print(f"\nRESULT: {passed}/{len(results)} passed")
report={"passed":passed,"total":len(results),"results":[{"name":n,"passed":ok,"detail":d} for n,ok,d in results],"temp_dir":str(TMP)}
(ROOT/"Tests"/"api_smoke_results.json").write_text(json.dumps(report,indent=2))
if passed != len(results): sys.exit(1)
