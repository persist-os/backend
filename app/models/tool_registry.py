"""
Tool Metadata Model - Pydantic model for tool registry metadata.

Pattern: PT:3 (Schema & Data Law), L:III (Pydantic vs Convex)
"""

from typing import List, Optional, Callable, Any, Coroutine
from pydantic import BaseModel, Field


class ToolMetadata(BaseModel):
    """
    Metadata for a registered tool.
    
    Attributes:
        name: Tool identifier (e.g., "GmailTools")
        description: Human-readable description of the tool
        capabilities: List of capabilities this tool provides
        artifact_types: List of artifact types this tool can generate
        init_function: Callable that initializes the tool instance (takes user_id, returns tool instance or coroutine)
        requires_auth: Whether tool requires user authentication
        auth_type: Type of authentication required (e.g., "oauth2")
    """
    name: str
    description: str
    capabilities: List[str] = Field(default_factory=list)
    artifact_types: List[str] = Field(default_factory=list)
    init_function: Optional[Callable[[str], Any]] = None  # Can be sync or async
    requires_auth: bool = False
    auth_type: Optional[str] = None
    
    model_config = {
        "arbitrary_types_allowed": True,  # Allow Callable type
    }

