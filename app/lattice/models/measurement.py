"""Immutable measurement model for inter-agent lattice coordination."""

import json
import time
import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator


class Measurement(BaseModel):
    """
    Immutable measurement model for inter-agent coordination.
    
    Measurements are broadcast between agents via Redis pub/sub channels.
    This model ensures type safety and validation for all measurements.
    """
    
    source_agent: str = Field(..., description="Agent that emitted the measurement")
    target_agents: List[str] = Field(default_factory=list, description="Agents that should receive (empty = broadcast)")
    payload: Dict[str, Any] = Field(..., description="Measurement data (must be JSON-serializable)")
    timestamp: float = Field(default_factory=time.time, description="Unix timestamp in seconds")
    ttl: int = Field(..., gt=0, description="Time-to-live in seconds (must be > 0)")
    conversation_id: Optional[str] = Field(None, description="Conversation context")
    project_id: Optional[str] = Field(None, description="Project context")
    measurement_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique identifier (UUID)")
    
    model_config = ConfigDict(
        frozen=True,  # Immutable after creation
        populate_by_name=True,  # Support camelCase aliases if needed
    )
    
    @field_validator("payload")
    @classmethod
    def validate_payload_json_serializable(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        """Validate that payload is JSON-serializable."""
        try:
            json.dumps(v)
        except (TypeError, ValueError) as e:
            raise ValueError(f"Payload must be JSON-serializable: {e}")
        return v
    
    @field_validator("timestamp")
    @classmethod
    def validate_timestamp(cls, v: float) -> float:
        """Validate that timestamp is a valid Unix timestamp."""
        if v <= 0:
            raise ValueError("Timestamp must be a valid positive Unix timestamp")
        # Allow reasonable range (1970 to 2100)
        if v > 4102444800:  # Jan 1, 2100
            raise ValueError("Timestamp too far in the future")
        return v
    
    def model_dump(self, **kwargs) -> Dict[str, Any]:
        """Serialize to dictionary (JSON-compatible)."""
        return super().model_dump(**kwargs)
    
    @classmethod
    def model_validate(cls, data: Dict[str, Any]) -> "Measurement":
        """Deserialize from dictionary."""
        return super().model_validate(data)

