"""Immutable measurement model for inter-agent lattice coordination."""

import json
import time
import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator

from app.vn_lattice.compression_engine import get_vn_compression_engine
from app.vn_lattice.symbol_lexicon import SIGNAL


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
    
    def to_vn(self) -> str:
        """
        Serialize measurement to VN phonon format.
        
        Converts Measurement payload to VN-encoded phonon signal.
        Preserves all semantic information in VN format.
        
        Returns:
            VN-encoded string (e.g., "●SIGNAL|agent:task_extractor|state:COMPLETE|Ω:3_tasks|energy:0.95")
        """
        # Compress payload to VN format (use sync method)
        payload_str = json.dumps(self.payload)
        compression_engine = get_vn_compression_engine()
        vn_payload = compression_engine._extract_and_encode_sync(payload_str)
        
        # Build VN phonon signal
        parts = [
            f"{SIGNAL}|agent:{self.source_agent}",
            f"state:MEASUREMENT",
            f"Ω:{vn_payload}",
            f"energy:1.0",
            f"timestamp:{self.timestamp}",
        ]
        
        if self.target_agents:
            parts.append(f"targets:[{','.join(self.target_agents)}]")
        
        if self.conversation_id:
            parts.append(f"conversation:{self.conversation_id}")
        
        if self.project_id:
            parts.append(f"project:{self.project_id}")
        
        return "|".join(parts)
    
    @classmethod
    def from_vn(cls, vn_string: str) -> "Measurement":
        """
        Parse VN phonon string to Measurement.
        
        Decodes VN-encoded phonon back to Measurement format.
        
        Args:
            vn_string: VN-encoded phonon string
            
        Returns:
            Measurement instance
        """
        if not vn_string or "|" not in vn_string:
            raise ValueError(f"Invalid VN phonon format: {vn_string}")
        
        parts = vn_string.split("|")
        if not parts or not parts[0].startswith("●"):
            raise ValueError(f"Invalid VN phonon format: missing signal symbol")
        
        # Parse fields
        fields: Dict[str, str] = {}
        for part in parts[1:]:
            if ":" not in part:
                continue
            key, value = part.split(":", 1)
            fields[key] = value
        
        # Extract required fields
        source_agent = fields.get("agent", "unknown")
        omega = fields.get("Ω", "{}")
        timestamp = float(fields.get("timestamp", time.time()))
        
        # Decompress VN payload back to JSON (use sync method)
        compression_engine = get_vn_compression_engine()
        payload_str = compression_engine._decode_to_nl_sync(omega)
        
        # Parse payload JSON
        try:
            payload = json.loads(payload_str) if payload_str.startswith("{") else {"content": payload_str}
        except json.JSONDecodeError:
            # Fallback: use as string content
            payload = {"content": payload_str}
        
        # Extract optional fields
        target_agents = []
        if "targets" in fields:
            targets_str = fields["targets"].strip("[]")
            target_agents = [t.strip() for t in targets_str.split(",") if t.strip()]
        
        conversation_id = fields.get("conversation")
        project_id = fields.get("project")
        
        # Create Measurement
        return cls(
            source_agent=source_agent,
            target_agents=target_agents,
            payload=payload,
            timestamp=timestamp,
            ttl=300,  # Default TTL
            conversation_id=conversation_id,
            project_id=project_id,
        )

