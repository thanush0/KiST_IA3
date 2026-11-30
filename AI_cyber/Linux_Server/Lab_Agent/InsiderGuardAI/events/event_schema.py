from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from pydantic import BaseModel, Field, ConfigDict

class ActivityEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    agent_id: str
    user_id: str | None = None
    computer_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    event_type: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    agent_version: str = "1.0.0"

    def json_dict(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        if self.timestamp.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        return data
