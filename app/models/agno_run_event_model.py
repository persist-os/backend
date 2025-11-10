from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, ConfigDict

class AgnoRunEvent(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    run_id: Optional[str] = Field(None, description="Run identifier", alias="runId")
    agent_id: Optional[str] = Field(None, description="Agent identifier", alias="agentId")
    agent_type: Optional[str] = Field(None, description="Agent type", alias="agentType")
    agent_name: Optional[str] = Field(None, description="Agent name", alias="agentName")
    user_id: Optional[str] = Field(None, description="User identifier", alias="userId")
    session_id: Optional[str] = Field(None, description="Session identifier", alias="sessionId")
    event_type: str = Field(..., description="Event type", alias="eventType")
    event: Optional[Dict[str, Any]] = Field(None, description="Event payload", alias="event")
    created_at: Optional[int] = Field(None, description="Event timestamp", alias="createdAt")
    custom_type: Optional[str] = Field(None, description="Custom event type", alias="customType")
    telemetry_context: Optional[Dict[str, Any]] = Field(None, description="Telemetry context", alias="telemetryContext")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata", alias="metadata")

    def to_convex_payload(self) -> Dict[str, Any]:
        """Return a Convex-ready dictionary with aliases and without nulls."""
        return self.model_dump(by_alias=True, exclude_none=True)
