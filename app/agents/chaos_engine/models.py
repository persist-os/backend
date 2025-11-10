"""
Chaos Engine Models

Pydantic models for chaos engine functionality.
"""

from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
import time


class ChaosArmConfig(BaseModel):
    """Configuration for a chaos generation arm."""
    arm_id: str
    arm_name: str
    description: str
    system_prompt: str
    temperature: float = Field(..., ge=0.0, le=2.0)
    top_p: float = Field(..., ge=0.0, le=1.0)
    model: str = "gpt-4o"


class ChaosInsight(BaseModel):
    """A chaos insight generated for a user."""
    content: str
    arm_id: str
    arm_name: str
    generated_at: float = Field(default_factory=time.time)
    trigger_context: Optional[Dict[str, Any]] = None
    user_context_hash: Optional[str] = None
    used: bool = False
    used_by: Optional[str] = None
    used_at: Optional[float] = None


class ChaosGenerationRequest(BaseModel):
    """Request to generate chaos insights."""
    user_id: str
    user_message: str
    trigger_context: Dict[str, Any]
    arm_count: int = Field(default=3, ge=1, le=10)
