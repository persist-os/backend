"""
Prompt Generator Models - Structured output for prompt generation.

Defines models for prompt generator LLM output including prompt text and tool selection.
"""

from typing import Optional
from pydantic import BaseModel, ConfigDict


class PromptGenerationOutput(BaseModel):
    """
    Structured output from prompt generator LLM.
    
    Contains:
    - prompt: The generated prompt text
    - tool: Optional single tool name (granular, e.g., "send_email", "search_web")
    
    Critical: Only ONE tool per agent. Tool is optional (None if no tool needed).
    """
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        extra='ignore'
    )
    
    prompt: str
    tool: Optional[str] = None

