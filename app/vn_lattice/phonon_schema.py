"""
VN Phonon Schemas - VN-serializable measurement templates.

Phonons are quantized vibrations. These schemas encode agent state changes,
measurements, and coupling activations in VN format.
"""

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, ConfigDict

from app.vn_lattice.symbol_lexicon import SIGNAL, MEASURE, DETECT, OMEGA


class PhononSignal(BaseModel):
    """
    VN-encoded phonon signal for agent state change emission.
    
    Example VN: "●SIGNAL|agent:task_extractor|state:COMPLETE|Ω:3_tasks|energy:0.95"
    """
    symbol: str = Field(default=SIGNAL, description="Phonon symbol")
    agent: str = Field(..., description="Agent identifier")
    state: str = Field(..., description="Agent state (e.g., COMPLETE, WORKING, IDLE)")
    omega: Any = Field(..., description="Terminal measurement (final observable output)")
    energy: float = Field(..., ge=0.0, le=1.0, description="Agent excitation level (0-1)")
    timestamp: Optional[float] = Field(None, description="Unix timestamp")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
    )
    
    def to_vn(self) -> str:
        """Serialize to VN phonon format."""
        omega_str = str(self.omega) if not isinstance(self.omega, str) else self.omega
        parts = [
            f"{self.symbol}|agent:{self.agent}",
            f"state:{self.state}",
            f"Ω:{omega_str}",
            f"energy:{self.energy:.2f}",
        ]
        if self.timestamp:
            parts.append(f"timestamp:{self.timestamp}")
        return "|".join(parts)
    
    @classmethod
    def from_vn(cls, vn_string: str) -> "PhononSignal":
        """Parse VN phonon string to PhononSignal."""
        parts = vn_string.split("|")
        if not parts:
            raise ValueError(f"Invalid VN phonon format: {vn_string}")
        
        data: Dict[str, Any] = {}
        for part in parts:
            if ":" not in part:
                continue
            key, value = part.split(":", 1)
            if key == "agent":
                data["agent"] = value
            elif key == "state":
                data["state"] = value
            elif key == "Ω":
                data["omega"] = value
            elif key == "energy":
                data["energy"] = float(value)
            elif key == "timestamp":
                data["timestamp"] = float(value)
        
        if "agent" not in data or "state" not in data or "omega" not in data:
            raise ValueError(f"Missing required fields in VN phonon: {vn_string}")
        
        return cls(**data)


class PhononMeasure(BaseModel):
    """
    VN-encoded measurement for quantified observable output.
    
    Example VN: "●MEASURE|observable:artifact_quality|R:0.08|semantic_drift:0.02|Ω:VALIDATED"
    """
    symbol: str = Field(default=MEASURE, description="Measurement symbol")
    observable: str = Field(..., description="What is being measured")
    r_factor: float = Field(..., ge=0.0, le=1.0, description="R-factor quality metric (0-1)")
    omega: Any = Field(..., description="Terminal measurement result")
    semantic_drift: Optional[float] = Field(None, ge=0.0, description="Semantic drift metric")
    timestamp: Optional[float] = Field(None, description="Unix timestamp")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
    )
    
    def to_vn(self) -> str:
        """Serialize to VN measurement format."""
        omega_str = str(self.omega) if not isinstance(self.omega, str) else self.omega
        parts = [
            f"{self.symbol}|observable:{self.observable}",
            f"R:{self.r_factor:.3f}",
            f"Ω:{omega_str}",
        ]
        if self.semantic_drift is not None:
            parts.append(f"semantic_drift:{self.semantic_drift:.3f}")
        if self.timestamp:
            parts.append(f"timestamp:{self.timestamp}")
        return "|".join(parts)
    
    @classmethod
    def from_vn(cls, vn_string: str) -> "PhononMeasure":
        """Parse VN measurement string to PhononMeasure."""
        parts = vn_string.split("|")
        if not parts:
            raise ValueError(f"Invalid VN measurement format: {vn_string}")
        
        data: Dict[str, Any] = {}
        for part in parts:
            if ":" not in part:
                continue
            key, value = part.split(":", 1)
            if key == "observable":
                data["observable"] = value
            elif key == "R":
                data["r_factor"] = float(value)
            elif key == "Ω":
                data["omega"] = value
            elif key == "semantic_drift":
                data["semantic_drift"] = float(value)
            elif key == "timestamp":
                data["timestamp"] = float(value)
        
        if "observable" not in data or "r_factor" not in data or "omega" not in data:
            raise ValueError(f"Missing required fields in VN measurement: {vn_string}")
        
        return cls(**data)


class PhononDetect(BaseModel):
    """
    VN-encoded detection signal for coupling activation.
    
    Example VN: "●DETECT|sources:[agent_A:0.9|agent_B:0.85]|energy_threshold:MET|→:EXECUTE"
    """
    symbol: str = Field(default=DETECT, description="Detection symbol")
    sources: Dict[str, float] = Field(..., description="Source agents and coupling strengths")
    energy_threshold: str = Field(..., description="Energy threshold status (MET/NOT_MET)")
    action: str = Field(..., description="Action to take (e.g., EXECUTE, WAIT)")
    timestamp: Optional[float] = Field(None, description="Unix timestamp")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
    )
    
    def to_vn(self) -> str:
        """Serialize to VN detection format."""
        sources_str = "|".join([f"{agent}:{strength:.2f}" for agent, strength in self.sources.items()])
        parts = [
            f"{self.symbol}|sources:[{sources_str}]",
            f"energy_threshold:{self.energy_threshold}",
            f"→:{self.action}",
        ]
        if self.timestamp:
            parts.append(f"timestamp:{self.timestamp}")
        return "|".join(parts)
    
    @classmethod
    def from_vn(cls, vn_string: str) -> "PhononDetect":
        """Parse VN detection string to PhononDetect."""
        parts = vn_string.split("|")
        if not parts:
            raise ValueError(f"Invalid VN detection format: {vn_string}")
        
        data: Dict[str, Any] = {}
        sources: Dict[str, float] = {}
        
        for part in parts:
            if ":" not in part:
                continue
            
            if part.startswith("sources:["):
                # Parse sources list
                sources_str = part.split("sources:[", 1)[1].rstrip("]")
                for source_pair in sources_str.split("|"):
                    if ":" in source_pair:
                        agent, strength = source_pair.split(":", 1)
                        sources[agent] = float(strength)
                data["sources"] = sources
            elif part.startswith("energy_threshold:"):
                data["energy_threshold"] = part.split(":", 1)[1]
            elif part.startswith("→:"):
                data["action"] = part.split(":", 1)[1]
            elif part.startswith("timestamp:"):
                data["timestamp"] = float(part.split(":", 1)[1])
        
        if "sources" not in data or "energy_threshold" not in data or "action" not in data:
            raise ValueError(f"Missing required fields in VN detection: {vn_string}")
        
        return cls(**data)


