from datetime import datetime, timezone, timedelta
from .config import settings
from typing import Any
from pydantic import BaseModel, Field, ConfigDict, field_validator
from uuid import uuid4
EVENT_TYPES={"LOGIN_SUCCESS","LOGIN_FAILURE","FILE_ACCESS","SENSITIVE_RESOURCE_ACCESS","USB_CONNECTED","USB_TRANSFER","NETWORK_ACTIVITY","DATA_TRANSFER","AFTER_HOURS_ACTIVITY","EXTERNAL_CONNECTION","SYSTEM_ACTIVITY","LOGIN_ACTIVITY","FILE_ACTIVITY","USB_ACTIVITY","SYSTEM_HEALTH"}
class RegisterIn(BaseModel):
    hostname:str=Field(min_length=1,max_length=255)
    operating_system:str=Field(min_length=1,max_length=100)
    agent_version:str=Field(default="1.0.0",max_length=50)
class EventIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    event_id:str=Field(default_factory=lambda:str(uuid4()),min_length=1,max_length=128)
    agent_id:str=Field(min_length=1,max_length=64)
    user_id:str|None=Field(default=None,max_length=128)
    computer_id:str=Field(min_length=1,max_length=128)
    timestamp:datetime
    event_type:str
    metadata:dict[str,Any]=Field(default_factory=dict)
    agent_version:str="1.0.0"
    @field_validator("timestamp")
    @classmethod
    def aware_timestamp(cls,v):
        if v.tzinfo is None: raise ValueError("timestamp must include timezone")
        if v > datetime.now(timezone.utc)+timedelta(seconds=settings.clock_skew_tolerance_seconds): raise ValueError("timestamp cannot be in the future")
        return v.astimezone(timezone.utc)
    @field_validator("event_type")
    @classmethod
    def valid_type(cls,v):
        v=v.upper()
        if v not in EVENT_TYPES: raise ValueError("unsupported event_type")
        return v
class BatchIn(BaseModel):
    events:list[EventIn]=Field(min_length=1)
class LoginIn(BaseModel):
    username:str
    password:str
class AlertPatch(BaseModel):
    status:str|None=None
    assigned_analyst:str|None=None
    resolution_reason:str|None=None
class NoteIn(BaseModel):
    note:str=Field(min_length=1,max_length=4000)
