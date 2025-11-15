"""
Orchestrator Models - Structured output for widget orchestration decisions
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Dict, Any


class EmailIntent(BaseModel):
    """Email fetch intent from orchestrator analysis."""
    
    query_type: Literal["latest", "search", "unread", "by_sender", "by_date", "by_thread"] = Field(
        description="Type of email query: latest (most recent), search (by query string), unread (unread emails), by_sender (from specific sender), by_date (date range), by_thread (specific thread)"
    )
    
    search_query: Optional[str] = Field(
        default=None,
        description="Search query string for query_type=search (e.g., 'project X', 'meeting notes')"
    )
    
    sender: Optional[str] = Field(
        default=None,
        description="Sender email or name for query_type=by_sender (e.g., 'john@example.com', 'John')"
    )
    
    date_range: Optional[str] = Field(
        default=None,
        description="Date range for query_type=by_date (e.g., 'last week', '2025-01-01 to 2025-01-31')"
    )
    
    limit: int = Field(
        default=1,
        description="Number of emails to fetch (default: 1)"
    )
    
    read_status: Literal["all", "unread", "read"] = Field(
        default="all",
        description="Filter by read status: all (no filter), unread (only unread), read (only read)"
    )


class WidgetAction(BaseModel):
    """Widget action decision from orchestrator."""
    
    action: Literal["create", "update", "none"] = Field(
        description="Action to take: create new widget, update existing, or no action"
    )
    
    # For CREATE action
    widget_name: Optional[str] = Field(
        default=None,
        description="Name of widget to create (if action=create)"
    )
    mission: Optional[str] = Field(
        default=None,
        description="Mission statement for the widget (if action=create)"
    )
    capabilities: Optional[List[str]] = Field(
        default=None,
        description="Artifact types: report, analysis, structured_list, timeline, tracker, summary (if action=create)"
    )
    
    # For UPDATE action
    widget_name: Optional[str] = Field(
        default=None,
        description="EXACT name of existing widget to update (if action=update). Use the EXACT widget name from the context exactly as shown (e.g., if context shows \"Timeline Widget\", use \"Timeline Widget\" exactly). The system matches this programmatically."
    )
    update_reason: Optional[str] = Field(
        default=None,
        description="Why the widget should be updated (if action=update)"
    )
    
    # Common
    estimated_completion_minutes: Optional[int] = Field(
        default=None,
        description="Estimated time to completion in minutes"
    )


class OrchestratorDecision(BaseModel):
    """Structured output from orchestrator analysis."""
    
    # User-facing message (gets posted to chat)
    progress_message: str = Field(
        description="Natural language progress update for the user (3-5 sentences)"
    )
    
    # Widget action decision
    widget_action: WidgetAction = Field(
        description="Decision about widget creation, update, or no action"
    )
    
    should_update_cognitive_field: bool = Field(
        default=False,
        description="Whether to trigger cognitive field layer update based on new patterns detected"
    )
    
    # Internal metadata
    analysis_summary: str = Field(
        description="Brief internal summary of what was analyzed"
    )
    
    # A2A Note Fields - Rich announcement for agent network
    announcement: str = Field(
        description="Detailed conversational announcement for other agents. Should include analysis, action taken, and context. Example: 'Analyzed conversation. No widget action needed - user is in exploratory phase. Suggested title: \"HeyContext Idea Exploration\".'"
    )
    
    conversation_stage: Optional[str] = Field(
        default=None,
        description="Current conversation stage: 'brainstorming', 'initialization', 'expansion', 'refinement', 'maintenance', or 'active'"
    )
    
    user_intent: Optional[str] = Field(
        default=None,
        description="What the user is trying to accomplish (e.g., 'Explore ideas in HeyContext', 'Build trading system', 'Organize memoir')"
    )
    
    chat_promised: List[str] = Field(
        default_factory=list,
        description="What chat promised to deliver (e.g., ['sketch', 'example', 'prompt', 'timeline', 'report', 'tracker'])"
    )
    
    suggested_title: Optional[str] = Field(
        default=None,
        description="Suggested conversation or project title based on analysis"
    )
    
    needs_immediate_action: bool = Field(
        default=False,
        description="Whether immediate widget action is needed (true if action='create' or action='update', false if action='none')"
    )
    
    email_intent: Optional[EmailIntent] = Field(
        default=None,
        description="Email fetch intent if user request involves fetching emails"
    )

