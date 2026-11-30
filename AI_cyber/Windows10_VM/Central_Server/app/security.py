import base64, hashlib, hmac, json, os, time
from datetime import datetime, timezone, timedelta
from fastapi import Header, HTTPException, Depends
from sqlalchemy.orm import Session
from .db import get_db
from .models import Agent, Admin
from .config import settings
def hash_secret(value:str)->str: return hashlib.sha256(value.encode()).hexdigest()
def hash_password(password:str)->str:
    salt=os.urandom(16); rounds=310000
    dk=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,rounds)
    return f"pbkdf2_sha256${rounds}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"
def verify_password(password:str, stored:str)->bool:
    try:
        _,r,s,d=stored.split("$"); got=hashlib.pbkdf2_hmac("sha256",password.encode(),base64.b64decode(s),int(r))
        return hmac.compare_digest(got,base64.b64decode(d))
    except Exception: return False
def issue_admin_token(username:str, role:str)->str:
    payload=base64.urlsafe_b64encode(json.dumps({"sub":username,"role":role,"exp":int(time.time())+28800},separators=(",",":")).encode()).decode().rstrip("=")
    sig=hmac.new(settings.secret_key.encode(),payload.encode(),hashlib.sha256).hexdigest()
    return payload+"."+sig
def admin_from_token(token:str):
    try:
        payload,sig=token.split(".",1); expected=hmac.new(settings.secret_key.encode(),payload.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig,expected): return None
        data=json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))
        if data["exp"]<time.time(): return None
        return data
    except Exception: return None
def require_admin(authorization:str|None=Header(default=None), db:Session=Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401,"Administrator authentication required")
    data=admin_from_token(authorization[7:])
    if not data: raise HTTPException(401,"Invalid or expired administrator token")
    admin=db.query(Admin).filter_by(username=data["sub"],active=True).first()
    if not admin: raise HTTPException(401,"Administrator account unavailable")
    return admin
def require_agent(authorization:str|None=Header(default=None), db:Session=Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401,"Agent authentication required")
    token=authorization[7:]
    agent=db.query(Agent).filter_by(token_hash=hash_secret(token),status="ACTIVE",revoked_at=None).first()
    if not agent: raise HTTPException(401,"Invalid or revoked agent token")
    ttl=settings.agent_token_ttl_days
    if ttl and ttl>0:
        issued=agent.token_issued_at or agent.registered_at
        if issued and datetime.now(timezone.utc)>issued+timedelta(days=ttl):
            raise HTTPException(401,"Agent token expired; an administrator must rotate it")
    return agent
