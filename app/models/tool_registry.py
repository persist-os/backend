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
        use_cases: List of common use cases/scenarios where this tool is helpful
        user_intent_keywords: List of keywords/phrases that indicate user wants this tool
        example_requests: List of example user requests that would trigger this tool
        detailed_description: Extended description with context and examples
    """
    name: str
    description: str
    capabilities: List[str] = Field(default_factory=list)
    artifact_types: List[str] = Field(default_factory=list)
    init_function: Optional[Callable[[str], Any]] = None  # Can be sync or async
    requires_auth: bool = False
    auth_type: Optional[str] = None
    use_cases: List[str] = Field(default_factory=list, description="Common scenarios where this tool is helpful")
    user_intent_keywords: List[str] = Field(default_factory=list, description="Keywords/phrases that indicate user wants this tool")
    example_requests: List[str] = Field(default_factory=list, description="Example user requests that would trigger this tool")
    detailed_description: Optional[str] = Field(None, description="Extended description with context, examples, and use cases")
    
    model_config = {
        "arbitrary_types_allowed": True,  # Allow Callable type
    }

