import csv, io, json, logging, secrets, uuid, time
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Depends, HTTPException, Query, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError
from .config import settings
from .db import Base, engine, get_db, SessionLocal, ensure_schema
from .models import Agent, Activity, Prediction, Alert, AlertNote, Admin, AuditLog
from .schemas import RegisterIn, EventIn, BatchIn, LoginIn, AlertPatch, NoteIn
from .security import hash_secret, hash_password, verify_password, issue_admin_token, require_agent, require_admin
from .engine import analyse
from .detection import detector
_rate_buckets={}
logging.basicConfig(level=getattr(logging,settings.log_level.upper(),logging.INFO),format="%(asctime)s %(levelname)s %(name)s %(message)s")
log=logging.getLogger("insiderguard")
@asynccontextmanager
async def lifespan(app:FastAPI):
    if len(settings.secret_key)<32 or settings.secret_key.startswith("CHANGE-ME"):
        raise RuntimeError("SECRET_KEY must be a random value of at least 32 characters (see .env.example); refusing to start with an insecure signing key")
    if settings.agent_enrollment_secret and (len(settings.agent_enrollment_secret)<16 or settings.agent_enrollment_secret.upper().startswith(("SET-A-","CHANGE-ME"))):
        raise RuntimeError("AGENT_ENROLLMENT_SECRET is a placeholder or too short (min 16 chars); set a random value or leave empty")
    if not settings.agent_enrollment_secret:
        log.warning("AGENT_ENROLLMENT_SECRET is empty: ANY host that can reach this server can enroll an agent. Set it for production.")
    Base.metadata.create_all(bind=engine); ensure_schema()
    with SessionLocal() as db:
        if not db.query(Admin).filter_by(username=settings.admin_bootstrap_username).first():
            if settings.admin_bootstrap_password=="CHANGE-ME-NOW" or settings.secret_key.startswith("CHANGE-ME"):
                log.warning("Bootstrap admin not created: change ADMIN_BOOTSTRAP_PASSWORD and SECRET_KEY in .env")
            else:
                db.add(Admin(username=settings.admin_bootstrap_username,password_hash=hash_password(settings.admin_bootstrap_password),role="ADMIN")); db.commit()
    yield
app=FastAPI(title=settings.app_name,version="1.0.0",description="Defensive lab activity monitoring and investigation API",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=settings.cors_origin_list,allow_credentials=False,allow_methods=["GET","POST","PATCH"],allow_headers=["Authorization","Content-Type","X-Request-ID"])
@app.middleware("http")
async def request_context(request:Request,call_next):
    # Lightweight per-process guardrail; enforce distributed limits at the private reverse proxy in production.
    key=(request.client.host if request.client else "unknown", request.url.path)
    now=time.time()
    limit=10 if request.url.path=="/api/v1/auth/login" else 30 if request.url.path=="/api/v1/agents/register" else 300
    if len(_rate_buckets)>5000:
        for k in [k for k,v in _rate_buckets.items() if not v or now-v[-1]>=60]: _rate_buckets.pop(k,None)
    recent=[t for t in _rate_buckets.get(key,[]) if now-t<60]
    if len(recent)>=limit:
        from starlette.responses import JSONResponse
        return JSONResponse({"detail":"Rate limit exceeded"},status_code=429)
    recent.append(now); _rate_buckets[key]=recent
    request.state.request_id=request.headers.get("X-Request-ID",str(uuid.uuid4()))
    response=await call_next(request); response.headers["X-Request-ID"]=request.state.request_id
    response.headers["X-Content-Type-Options"]="nosniff"; response.headers["Cache-Control"]="no-store"
    return response
@app.get("/health")
def health(db:Session=Depends(get_db)):
    try: db.execute(func.count(Agent.id).select()); database=True
    except Exception: database=False
    return {"status":"ok" if database else "degraded","api_version":"1.0.0","database_connected":database,"ml_model_available":detector.available,"server_timestamp":datetime.now(timezone.utc).isoformat()}
@app.get("/system/status")
def system_status(db:Session=Depends(get_db),admin=Depends(require_admin)):
    return {"api":"healthy","database":"healthy","database_dialect":engine.dialect.name,"ml_model":"available" if detector.available else "unavailable","ml_load_error":detector.load_error,
            "model_name":detector.metadata.get("model_name",settings.active_model_name or "Configured model") if detector.available else "Rules baseline","model_version":str(detector.metadata.get("model_version","unknown")) if detector.available else "1.0",
            "last_event_at":db.query(func.max(Activity.event_timestamp)).scalar(),"agents_total":db.query(Agent).count(),
            "agents_online":db.query(Agent).filter(Agent.status=="ACTIVE",Agent.last_seen>=datetime.now(timezone.utc)-timedelta(seconds=settings.heartbeat_offline_seconds)).count()}
@app.get("/api/v1/system/config")
def system_config(admin=Depends(require_admin)):
    """Read-only, non-secret operating parameters. The server has no runtime-editable configuration."""
    return {"editable":False,"config":{"heartbeat_offline_seconds":settings.heartbeat_offline_seconds,"max_batch_size":settings.max_batch_size,"agent_token_ttl_days":settings.agent_token_ttl_days,
            "clock_skew_tolerance_seconds":settings.clock_skew_tolerance_seconds,"enrollment_code_required":bool(settings.agent_enrollment_secret),"ml_model_available":detector.available,
            "model_hash_pinned":bool(settings.model_sha256),"alert_threshold_rule_score":settings.alert_min_score,"high_threshold_rule_score":70,"database_dialect":engine.dialect.name}}
@app.post("/api/v1/auth/login")
def login(data:LoginIn,db:Session=Depends(get_db)):
    admin=db.query(Admin).filter_by(username=data.username,active=True).first()
    if not admin or not verify_password(data.password,admin.password_hash):
        db.add(AuditLog(actor=data.username[:80],action="ADMIN_LOGIN_FAILED",resource="auth",details={})); db.commit()
        raise HTTPException(401,"Invalid username or password")
    db.add(AuditLog(actor=admin.username,action="ADMIN_LOGIN",resource="auth",details={})); db.commit()
    return {"access_token":issue_admin_token(admin.username,admin.role),"token_type":"bearer","expires_in":28800}
@app.post("/api/v1/agents/register")
def register(data:RegisterIn,db:Session=Depends(get_db),enrollment_code:str|None=Header(default=None,alias="X-Enrollment-Code")):
    # Set AGENT_ENROLLMENT_SECRET to close registration to devices provisioned out-of-band.
    if settings.agent_enrollment_secret and not secrets.compare_digest(enrollment_code or "",settings.agent_enrollment_secret):
        raise HTTPException(403,"Valid enrollment code required")
    agent_id="AG_"+uuid.uuid4().hex[:16].upper(); token=secrets.token_urlsafe(40)
    row=Agent(id=agent_id,computer_name=data.hostname,operating_system=data.operating_system,agent_version=data.agent_version,token_hash=hash_secret(token),last_seen=datetime.now(timezone.utc),token_issued_at=datetime.now(timezone.utc))
    db.add(row); db.add(AuditLog(actor="agent-enrollment",action="REGISTER",resource=agent_id,details={"os":data.operating_system})); db.commit()
    return {"agent_id":agent_id,"token":token,"status":"ACTIVE"}
@app.post("/api/v1/agents/heartbeat")
def heartbeat(payload:dict,agent:Agent=Depends(require_agent),db:Session=Depends(get_db)):
    agent.last_seen=datetime.now(timezone.utc); db.commit()
    return {"accepted":True,"agent_id":agent.id,"server_timestamp":datetime.now(timezone.utc).isoformat()}
@app.post("/api/v1/agents/{agent_id}/rotate-token")
def rotate_agent_token(agent_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    agent=db.get(Agent,agent_id)
    if not agent or agent.status!="ACTIVE": raise HTTPException(404,"Active agent not found")
    token=secrets.token_urlsafe(40); agent.token_hash=hash_secret(token); agent.token_issued_at=datetime.now(timezone.utc)
    db.add(AuditLog(actor=admin.username,action="ROTATE_AGENT_TOKEN",resource=agent_id,details={}))
    db.commit()
    return {"agent_id":agent_id,"token":token,"message":"Store this token securely; it will not be shown again"}
@app.get("/api/v1/agents")
def agents(db:Session=Depends(get_db),admin=Depends(require_admin),limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0)):
    total=db.query(Agent).count()
    rows=db.query(Agent).order_by(desc(Agent.registered_at)).offset(offset).limit(limit).all()
    now=datetime.now(timezone.utc)
    return {"items":[{"agent_id":a.id,"computer_name":a.computer_name,"operating_system":a.operating_system,"agent_version":a.agent_version,"status":a.status,"last_seen":a.last_seen,"online":bool(a.status=="ACTIVE" and a.last_seen and a.last_seen>=now-timedelta(seconds=settings.heartbeat_offline_seconds))} for a in rows],"total":total,"limit":limit,"offset":offset}
@app.get("/api/v1/agents/{agent_id}")
def get_agent(agent_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    a=db.get(Agent,agent_id)
    if not a: raise HTTPException(404,"Agent not found")
    return {"agent_id":a.id,"computer_name":a.computer_name,"operating_system":a.operating_system,"agent_version":a.agent_version,"status":a.status,"last_seen":a.last_seen}
@app.patch("/api/v1/agents/{agent_id}/status")
def agent_status(agent_id:str,payload:dict,db:Session=Depends(get_db),admin=Depends(require_admin)):
    a=db.get(Agent,agent_id)
    if not a: raise HTTPException(404,"Agent not found")
    status=payload.get("status")
    if status not in {"ACTIVE","REVOKED","DISABLED"}: raise HTTPException(400,"status must be ACTIVE, DISABLED or REVOKED")
    a.status=status; a.revoked_at=datetime.now(timezone.utc) if status=="REVOKED" else None
    db.add(AuditLog(actor=admin.username,action="AGENT_STATUS",resource=agent_id,details={"status":status})); db.commit()
    return {"agent_id":a.id,"status":a.status}
def process_event(ev:EventIn,agent:Agent,db:Session):
    if ev.agent_id!=agent.id: raise HTTPException(403,"Event agent_id does not match authenticated agent")
    if ev.computer_id!=agent.computer_name: raise HTTPException(403,"Event computer_id does not match registered computer")
    if db.query(Activity).filter_by(event_id=ev.event_id).first(): return False
    row=Activity(event_id=ev.event_id,agent_id=agent.id,computer_id=ev.computer_id,user_id=ev.user_id,event_type=ev.event_type,event_timestamp=ev.timestamp,metadata_json=ev.metadata)
    db.add(row); db.flush()
    result=analyse(ev)
    pred=Prediction(prediction_id=result["prediction_id"],event_id=ev.event_id,user_id=ev.user_id,computer_id=ev.computer_id,predicted_class=result["predicted_class"],risk_level=result["risk_level"],risk_score=result["risk_score"],model_name=result["model_name"],model_version=result["model_version"],inference_ms=result["inference_ms"],risk_reasons=result["risk_reasons"])
    db.add(pred)
    if result["risk_score"]>=settings.alert_min_score:
        alert=Alert(alert_id="ALT_"+uuid.uuid4().hex[:16],event_id=ev.event_id,prediction_id=result["prediction_id"],user_id=ev.user_id,computer_id=ev.computer_id,event_type=ev.event_type,risk_score=result["risk_score"],severity=result["risk_level"],reason="; ".join(result["risk_reasons"]) or "Configured detection condition met")
        db.add(alert)
    return True
def _ingest(events,agent,db):
    """Persist events atomically. Returns (newly_accepted_ids, duplicate_ids). A concurrent insert of the same
    event_id (unique constraint) is retried once so it is reported as a duplicate instead of an HTTP 500."""
    for attempt in (1,2):
        accepted,dups=[],[]
        try:
            for ev in events:
                (accepted if process_event(ev,agent,db) else dups).append(ev.event_id)
            db.commit(); return accepted,dups
        except IntegrityError:
            db.rollback()
            if attempt==2: raise
        except Exception: db.rollback(); raise
@app.post("/api/v1/activity")
def activity(ev:EventIn,agent:Agent=Depends(require_agent),db:Session=Depends(get_db)):
    accepted,dups=_ingest([ev],agent,db)
    return {"accepted":bool(accepted),"accepted_event_ids":accepted,"duplicate_event_ids":dups,"acknowledged_event_ids":accepted+dups}
@app.post("/api/v1/activity/batch")
def activity_batch(batch:BatchIn,agent:Agent=Depends(require_agent),db:Session=Depends(get_db)):
    if len(batch.events)>settings.max_batch_size: raise HTTPException(413,f"Batch limit is {settings.max_batch_size}")
    accepted,dups=_ingest(batch.events,agent,db)
    agent.last_seen=datetime.now(timezone.utc); db.commit()
    # acknowledged_event_ids = everything now durably stored (new + already-stored duplicates). Agents must treat
    # these as delivered; otherwise a retried batch whose first response was lost is re-sent forever.
    return {"accepted":True,"accepted_event_ids":accepted,"duplicate_event_ids":dups,"acknowledged_event_ids":accepted+dups,"duplicate_count":len(dups)}
def _like(t):
    return "%"+t.replace("\\","\\\\").replace("%","\\%").replace("_","\\_")+"%"
def _aware(d):
    return None if d is None else (d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc))
def _activity_q(db,user_id,computer_id,event_type,start,end,text):
    q=db.query(Activity)
    if user_id:q=q.filter(Activity.user_id==user_id)
    if computer_id:q=q.filter(Activity.computer_id==computer_id)
    if event_type:q=q.filter(Activity.event_type==event_type.upper())
    if start:q=q.filter(Activity.event_timestamp>=_aware(start))
    if end:q=q.filter(Activity.event_timestamp<_aware(end))
    if text:
        like=_like(text); q=q.filter((Activity.event_id.ilike(like,escape="\\"))|(Activity.event_type.ilike(like,escape="\\"))|(Activity.computer_id.ilike(like,escape="\\")))
    return q
def _csv_safe(v):
    s="" if v is None else (json.dumps(v,default=str) if isinstance(v,(dict,list)) else str(v))
    return "'"+s if s[:1] in ("=","+","-","@","\t","\r") else s   # spreadsheet formula-injection guard
@app.get("/api/v1/activity/export")
def activity_export(db:Session=Depends(get_db),admin=Depends(require_admin),user_id:str|None=None,computer_id:str|None=None,event_type:str|None=None,start:datetime|None=None,end:datetime|None=None,limit:int=Query(10000,ge=1,le=50000)):
    rows=_activity_q(db,user_id,computer_id,event_type,start,end,None).order_by(desc(Activity.event_timestamp)).limit(limit).all()
    buf=io.StringIO(); w=csv.writer(buf); cols=["event_id","timestamp","user_id","computer_id","agent_id","event_type","processing_status","metadata"]; w.writerow(cols)
    for x in rows: w.writerow([_csv_safe(v) for v in (x.event_id,x.event_timestamp.isoformat(),x.user_id,x.computer_id,x.agent_id,x.event_type,x.processing_status,x.metadata_json)])
    db.add(AuditLog(actor=admin.username,action="ACTIVITY_EXPORT",resource="activity/export",details={"rows":len(rows)})); db.commit()
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=activity.csv"})
@app.get("/api/v1/activity")
def list_activity(db:Session=Depends(get_db),admin=Depends(require_admin),limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0),user_id:str|None=None,computer_id:str|None=None,event_type:str|None=None,start:datetime|None=None,end:datetime|None=None,text:str|None=Query(None,alias="q")):
    q=_activity_q(db,user_id,computer_id,event_type,start,end,text)
    total=q.count()
    rows=q.order_by(desc(Activity.event_timestamp)).offset(offset).limit(limit).all()
    return {"total":total,"items":[{"event_id":x.event_id,"agent_id":x.agent_id,"user_id":x.user_id,"computer_id":x.computer_id,"event_type":x.event_type,"timestamp":x.event_timestamp,"ingested_at":x.ingested_at,"processing_status":x.processing_status,"metadata":x.metadata_json} for x in rows],"limit":limit,"offset":offset}
@app.get("/api/v1/activity/{event_id}")
def activity_detail(event_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    x=db.query(Activity).filter_by(event_id=event_id).first()
    if not x: raise HTTPException(404,"Event not found")
    return {"event_id":x.event_id,"agent_id":x.agent_id,"user_id":x.user_id,"computer_id":x.computer_id,"event_type":x.event_type,"timestamp":x.event_timestamp,"metadata":x.metadata_json}
@app.get("/api/v1/predictions")
def predictions(db:Session=Depends(get_db),admin=Depends(require_admin),limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0),user_id:str|None=None,risk_level:str|None=None,predicted_class:str|None=None):
    q=db.query(Prediction)
    if user_id:q=q.filter(Prediction.user_id==user_id)
    if risk_level:q=q.filter(Prediction.risk_level==risk_level.upper())
    if predicted_class:q=q.filter(Prediction.predicted_class==predicted_class)
    total=q.count()
    rows=q.order_by(desc(Prediction.created_at)).offset(offset).limit(limit).all()
    return {"items":[{"prediction_id":p.prediction_id,"event_id":p.event_id,"user_id":p.user_id,"computer_id":p.computer_id,"predicted_class":p.predicted_class,"risk_level":p.risk_level,"risk_score":p.risk_score,"model_name":p.model_name,"model_version":p.model_version,"inference_ms":p.inference_ms,"risk_reasons":p.risk_reasons,"timestamp":p.created_at} for p in rows],"total":total,"limit":limit,"offset":offset}
@app.get("/api/v1/predictions/{prediction_id}")
def prediction_detail(prediction_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    p=db.query(Prediction).filter_by(prediction_id=prediction_id).first()
    if not p: raise HTTPException(404,"Prediction not found")
    return {"prediction_id":p.prediction_id,"event_id":p.event_id,"user_id":p.user_id,"computer_id":p.computer_id,"predicted_class":p.predicted_class,"risk_level":p.risk_level,"risk_score":p.risk_score,"model_name":p.model_name,"model_version":p.model_version,"risk_reasons":p.risk_reasons,"timestamp":p.created_at,"score_type":"uncalibrated_model_label_with_rule_score" if p.model_name!="Rules baseline" else "rule_points_0_100_not_a_probability"}
@app.get("/api/v1/alerts")
def alerts(db:Session=Depends(get_db),admin=Depends(require_admin),limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0),status:str|None=None,severity:str|None=None,text:str|None=Query(None,alias="q")):
    q=db.query(Alert)
    if status:q=q.filter(Alert.status==status.upper())
    if severity:q=q.filter(Alert.severity==severity.upper())
    if text:
        like=_like(text); q=q.filter((Alert.alert_id.ilike(like,escape="\\"))|(Alert.user_id.ilike(like,escape="\\"))|(Alert.computer_id.ilike(like,escape="\\"))|(Alert.event_type.ilike(like,escape="\\")))
    total=q.count()
    rows=q.order_by(desc(Alert.created_at)).offset(offset).limit(limit).all()
    return {"items":[{"alert_id":a.alert_id,"event_id":a.event_id,"timestamp":a.created_at,"user_id":a.user_id,"computer_id":a.computer_id,"event_type":a.event_type,"risk_score":a.risk_score,"severity":a.severity,"reason":a.reason,"prediction_id":a.prediction_id,"status":a.status,"assigned_analyst":a.assigned_analyst,"updated_at":a.updated_at} for a in rows],"total":total,"limit":limit,"offset":offset}
def _notes(db,alert_id):
    return [{"id":n.id,"author":n.author,"note":n.note,"created_at":n.created_at} for n in db.query(AlertNote).filter_by(alert_id=alert_id).order_by(AlertNote.created_at,AlertNote.id).all()]
@app.get("/api/v1/alerts/{alert_id}/notes")
def alert_notes(alert_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    if not db.query(Alert).filter_by(alert_id=alert_id).first(): raise HTTPException(404,"Alert not found")
    return {"items":_notes(db,alert_id)}
@app.get("/api/v1/alerts/{alert_id}")
def alert_detail(alert_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    a=db.query(Alert).filter_by(alert_id=alert_id).first()
    if not a: raise HTTPException(404,"Alert not found")
    return {"alert_id":a.alert_id,"event_id":a.event_id,"timestamp":a.created_at,"user_id":a.user_id,"computer_id":a.computer_id,"event_type":a.event_type,"risk_score":a.risk_score,"severity":a.severity,"reason":a.reason,"prediction_id":a.prediction_id,"status":a.status,"assigned_analyst":a.assigned_analyst,"updated_at":a.updated_at,"notes":_notes(db,alert_id)}
@app.patch("/api/v1/alerts/{alert_id}")
def update_alert(alert_id:str,patch:AlertPatch,db:Session=Depends(get_db),admin=Depends(require_admin)):
    a=db.query(Alert).filter_by(alert_id=alert_id).first()
    if not a: raise HTTPException(404,"Alert not found")
    if patch.status and patch.status.upper() not in {"NEW","ACKNOWLEDGED","INVESTIGATING","RESOLVED","FALSE_POSITIVE"}: raise HTTPException(400,"Invalid alert status")
    if patch.status:a.status=patch.status.upper()
    if patch.assigned_analyst is not None:a.assigned_analyst=patch.assigned_analyst
    db.add(AuditLog(actor=admin.username,action="UPDATE_ALERT",resource=alert_id,details={"status":a.status,"resolution_reason":patch.resolution_reason}))
    db.commit()
    return {"alert_id":a.alert_id,"status":a.status,"assigned_analyst":a.assigned_analyst}
@app.post("/api/v1/alerts/{alert_id}/notes")
def add_note(alert_id:str,data:NoteIn,db:Session=Depends(get_db),admin=Depends(require_admin)):
    if not db.query(Alert).filter_by(alert_id=alert_id).first(): raise HTTPException(404,"Alert not found")
    n=AlertNote(alert_id=alert_id,author=admin.username,note=data.note); db.add(n)
    db.add(AuditLog(actor=admin.username,action="ADD_ALERT_NOTE",resource=alert_id,details={"length":len(data.note)})); db.commit()
    return {"id":n.id,"alert_id":alert_id,"created_at":n.created_at}
@app.get("/api/v1/dashboard/overview")
def overview(db:Session=Depends(get_db),admin=Depends(require_admin)):
    now=datetime.now(timezone.utc); online=db.query(Agent).filter(Agent.last_seen>=now-timedelta(seconds=settings.heartbeat_offline_seconds),Agent.status=="ACTIVE").count()
    return {"computers_total":db.query(Agent).count(),"computers_online":online,"events_total":db.query(Activity).count(),"alerts_open":db.query(Alert).filter(Alert.status.in_(["NEW","ACKNOWLEDGED","INVESTIGATING"])).count(),"high_risk_alerts":db.query(Alert).filter(Alert.severity=="HIGH",Alert.status!="RESOLVED").count(),"predictions_total":db.query(Prediction).count(),"ml_model_available":detector.available}
@app.get("/api/v1/dashboard/alert-summary")
def alert_summary(db:Session=Depends(get_db),admin=Depends(require_admin)):
    return {"by_severity":{s:db.query(Alert).filter_by(severity=s).count() for s in ["LOW","MEDIUM","HIGH"]},"by_status":{s:db.query(Alert).filter_by(status=s).count() for s in ["NEW","ACKNOWLEDGED","INVESTIGATING","RESOLVED","FALSE_POSITIVE"]}}
@app.get("/api/v1/dashboard/activity-trends")
def trends(days:int=Query(7,ge=1,le=90),db:Session=Depends(get_db),admin=Depends(require_admin)):
    since=datetime.now(timezone.utc)-timedelta(days=days)
    rows=db.query(Activity).filter(Activity.event_timestamp>=since).order_by(Activity.event_timestamp).all()
    buckets={}
    for x in rows:
        key=x.event_timestamp.date().isoformat(); buckets[key]=buckets.get(key,0)+1
    return {"days":days,"items":[{"date":k,"event_count":v} for k,v in sorted(buckets.items())]}
@app.get("/api/v1/computers")
def computers(db:Session=Depends(get_db),admin=Depends(require_admin)):
    now=datetime.now(timezone.utc)
    return {"items":[{"computer_id":a.id,"name":a.computer_name,"operating_system":a.operating_system,"agent_version":a.agent_version,"status":a.status,"last_seen":a.last_seen,"registered_at":a.registered_at,"online":bool(a.status=="ACTIVE" and a.last_seen and a.last_seen>=now-timedelta(seconds=settings.heartbeat_offline_seconds))} for a in db.query(Agent).order_by(desc(Agent.registered_at)).all()]}
@app.get("/api/v1/computers/{computer_id}")
def computer_detail(computer_id:str,db:Session=Depends(get_db),admin=Depends(require_admin)):
    return get_agent(computer_id,db,admin)
@app.get("/api/v1/users")
def users(db:Session=Depends(get_db),admin=Depends(require_admin)):
    rows=db.query(Activity.user_id,func.count(Activity.id),func.max(Activity.event_timestamp)).filter(Activity.user_id.is_not(None)).group_by(Activity.user_id).all()
    return {"items":[{"user_id":x[0],"activity_count":x[1],"last_activity":x[2]} for x in rows]}
@app.get("/api/v1/users/{user_id}")
def user_detail(user_id:str,db:Session=Depends(get_db),admin=Depends(require_admin),days:int=Query(30,ge=1,le=365)):
    count=db.query(Activity).filter_by(user_id=user_id).count()
    if not count: raise HTTPException(404,"User not found")
    since=datetime.now(timezone.utc)-timedelta(days=days)
    by=dict(db.query(Activity.event_type,func.count(Activity.id)).filter(Activity.user_id==user_id,Activity.event_timestamp>=since).group_by(Activity.event_type).all())
    last=db.query(func.max(Activity.event_timestamp)).filter_by(user_id=user_id).scalar()
    return {"user_id":user_id,"activity_count":count,"last_activity":last,"days":days,"events_in_period":sum(by.values()),"by_event_type":by}
@app.get("/api/v1/models")
def models(admin=Depends(require_admin)):
    return {"items":[{"name":settings.active_model_name or "Rules baseline","available":detector.available,"version":detector.metadata.get("model_version","1.0" if not detector.available else "unknown"),"type":"configured joblib pipeline" if detector.available else "transparent rule baseline"}]}
@app.get("/api/v1/models/active")
def active_model(admin=Depends(require_admin)):
    return {"available":detector.available,"name":settings.active_model_name or "Rules baseline","load_error":detector.load_error}
@app.get("/api/v1/models/metrics")
def model_metrics(db:Session=Depends(get_db),admin=Depends(require_admin)):
    return {"predictions":db.query(Prediction).count(),"active_model":settings.active_model_name or "Rules baseline","ml_model_available":detector.available,"calibrated_probability_available":False,
            "evaluation_metrics":detector.metadata.get("metrics") if detector.available else None,
            "evaluation_source":"operator-supplied model metadata; not verified or computed by this server" if detector.available and detector.metadata.get("metrics") else None}
@app.get("/api/v1/reports/summary")
def report_summary(db:Session=Depends(get_db),admin=Depends(require_admin)):
    db.add(AuditLog(actor=admin.username,action="REPORT_SUMMARY",resource="reports/summary",details={})); db.commit()
    return {**overview(db,admin),"alert_summary":alert_summary(db,admin),"generated_at":datetime.now(timezone.utc).isoformat(),"generated_by":admin.username}
@app.get("/api/v1/reports/export")
def report_export(db:Session=Depends(get_db),admin=Depends(require_admin),limit:int=Query(1000,ge=1,le=10000)):
    db.add(AuditLog(actor=admin.username,action="REPORT_EXPORT",resource="reports/export",details={"limit":limit})); db.commit()
    return {"items":[{"alert_id":a.alert_id,"event_id":a.event_id,"severity":a.severity,"risk_score":a.risk_score,"status":a.status,"created_at":a.created_at.isoformat(),"user_id":a.user_id,"computer_id":a.computer_id,"event_type":a.event_type,"reason":a.reason,"assigned_analyst":a.assigned_analyst} for a in db.query(Alert).order_by(desc(Alert.created_at)).limit(limit).all()]}
@app.get("/api/v1/audit-logs")
def audit_logs(db:Session=Depends(get_db),admin=Depends(require_admin),limit:int=Query(100,ge=1,le=500),offset:int=Query(0,ge=0),action:str|None=None,actor:str|None=None,resource:str|None=None,start:datetime|None=None,end:datetime|None=None):
    q=db.query(AuditLog)
    if action:q=q.filter(AuditLog.action==action)
    if actor:q=q.filter(AuditLog.actor==actor)
    if resource:q=q.filter(AuditLog.resource==resource)
    if start:q=q.filter(AuditLog.created_at>=_aware(start))
    if end:q=q.filter(AuditLog.created_at<_aware(end))
    total=q.count()
    rows=q.order_by(desc(AuditLog.created_at),desc(AuditLog.id)).offset(offset).limit(limit).all()
    return {"total":total,"actions":sorted(x[0] for x in db.query(AuditLog.action).distinct().all()),"items":[{"id":a.id,"actor":a.actor,"action":a.action,"resource":a.resource,"created_at":a.created_at,"details":a.details} for a in rows],"limit":limit,"offset":offset}
@app.get("/api/v1/dashboard/summary")
def dashboard_summary(days:int=Query(7,ge=1,le=365),db:Session=Depends(get_db),admin=Depends(require_admin)):
    """Aggregates computed in SQL over the period so the Administrator System never has to page through raw rows."""
    now=datetime.now(timezone.utc); since=now-timedelta(days=days)
    day=lambda col:func.date(col)
    agents_=db.query(Agent).all(); cs={}
    for a in agents_:
        k=("Online" if a.last_seen and a.last_seen>=now-timedelta(seconds=settings.heartbeat_offline_seconds) else "Offline") if a.status=="ACTIVE" else a.status.capitalize()
        cs[k]=cs.get(k,0)+1
    risk=dict(db.query(Prediction.risk_level,func.count(Prediction.id)).filter(Prediction.created_at>=since).group_by(Prediction.risk_level).all())
    sev=dict(db.query(Alert.severity,func.count(Alert.id)).filter(Alert.created_at>=since).group_by(Alert.severity).all())
    return {"days":days,"users_total":db.query(Activity.user_id).filter(Activity.user_id.is_not(None)).distinct().count(),
        "computers_total":len(agents_),"computer_status":cs,"events_total":db.query(Activity).count(),
        "events_in_period":db.query(Activity).filter(Activity.event_timestamp>=since).count(),
        "predictions_by_risk":risk,"alerts_by_severity":sev,
        "alerts_by_event_type":dict(db.query(Alert.event_type,func.count(Alert.id)).filter(Alert.created_at>=since).group_by(Alert.event_type).all()),
        "open_alerts":db.query(Alert).filter(Alert.status.in_(["NEW","INVESTIGATING"])).count(),
        "high_risk_alerts":db.query(Alert).filter(Alert.severity=="HIGH",Alert.status.in_(["NEW","INVESTIGATING"])).count(),
        "events_by_day":[{"date":str(d),"count":c} for d,c in db.query(day(Activity.event_timestamp),func.count(Activity.id)).filter(Activity.event_timestamp>=since).group_by(day(Activity.event_timestamp)).order_by(day(Activity.event_timestamp)).all()],
        "alerts_by_day":[{"date":str(d),"count":c} for d,c in db.query(day(Alert.created_at),func.count(Alert.id)).filter(Alert.created_at>=since).group_by(day(Alert.created_at)).order_by(day(Alert.created_at)).all()]}
