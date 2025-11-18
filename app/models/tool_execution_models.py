"""
Tool Execution Models

Pydantic models for tool execution service.
"""
from pydantic import BaseModel
from typing import List, Dict, Any, Optional


class ToolExecutionResult(BaseModel):
    """
    Result from tool execution service.
    
    Fields:
        success: Whether tool execution succeeded
        tool_calls: List of tool call data dictionaries
        a2a_note_id: ID of A2A note posted (if successful)
        error: Error message if execution failed
    """
    success: bool
    tool_calls: List[Dict[str, Any]] = []
    a2a_note_id: Optional[str] = None
    error: Optional[str] = None

