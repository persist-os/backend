"""
Chat Agent Tools - Agent-to-Agent Communication

Chat has ONE tool it calls after responding to user:
- report_to_agents: Network-wide A2A announcement

This creates a shared context that ALL agents can read:
- Orchestrator (creates widgets)
- Nexus (extracts intelligence)
- Echo (monitors widget needs)
- Future agents...
"""
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from agno.tools import tool
import logging

logger = logging.getLogger(__name__)


class ChatA2AReport(BaseModel):
    """
    Chat's report to the agent network after responding to user.
    
    Conversational + structured for all agents to understand.
    """
    announcement: str = Field(
        description="Conversational summary for agents (2-3 sentences)"
    )
    user_intent: str = Field(
        description="What user is trying to accomplish"
    )
    chat_promised: List[str] = Field(
        default=[],
        description="What chat committed to help with"
    )
    widget_families_mentioned: List[str] = Field(
        default=[],
        description="Widget types discussed (timeline, tracker, analysis, report, summary, structured_list)"
    )
    conversation_stage: str = Field(
        default="ongoing",
        description="brainstorming|planning|executing|reviewing|complete"
    )
    needs_immediate_action: bool = Field(
        default=False,
        description="True if user needs widgets/actions created NOW"
    )
    metadata: Dict[str, Any] = Field(
        default={},
        description="Additional context for agents"
    )


@tool
async def report_to_agents(
    announcement: str,
    user_intent: str,
    chat_promised: List[str],
    widget_families_mentioned: List[str],
    conversation_stage: str = "ongoing",
    needs_immediate_action: bool = False,
    suggested_title: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> str:
    """
    Chat's A2A (Agent-to-Agent) report after responding to user.
    
    Call this AFTER responding to user to inform the agent network.
    All agents (orchestrator, nexus, echo, etc.) can read this.
    
    Args:
        announcement: Conversational summary for agents (2-3 sentences)
            Example: "User wants to organize their memoir timeline. I suggested 
            creating a timeline widget and offered to help track character arcs."
        
        user_intent: What user is trying to accomplish
            Example: "Organize memoir chronologically and track character development"
        
        chat_promised: What you committed to help with
            Example: ["Create timeline", "Track character development"]
        
        widget_families_mentioned: Widget types discussed
            Options: timeline, tracker, analysis, report, summary, structured_list
            Example: ["timeline", "tracker"]
        
        conversation_stage: Current stage of conversation
            Options: brainstorming, planning, executing, reviewing, complete
            Default: ongoing
        
        needs_immediate_action: True if user needs widgets created NOW
            Default: False
        
        suggested_title: Optional 3-5 word title for conversation/project
            Example: "Travel Memoir: Europe 2023"
        
        metadata: Additional context
            Example: {"topic": "memoir", "urgency": "high"}
    
    Returns:
        Confirmation message
    
    Examples:
        # User asks for help organizing timeline
        await report_to_agents(
            announcement="User wants to organize their memoir timeline chronologically. I suggested creating a timeline widget to track events.",
            user_intent="Organize memoir events chronologically",
            chat_promised=["Create timeline widget", "Track events"],
            widget_families_mentioned=["timeline"],
            conversation_stage="planning",
            needs_immediate_action=True
        )
        
        # Casual conversation, no action needed
        await report_to_agents(
            announcement="User asked about writing tips. Provided general advice, no widgets needed.",
            user_intent="Get writing advice",
            chat_promised=[],
            widget_families_mentioned=[],
            conversation_stage="ongoing",
            needs_immediate_action=False
        )
    """
    try:
        from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
        
        # Build report
        report = ChatA2AReport(
            announcement=announcement,
            user_intent=user_intent,
            chat_promised=chat_promised,
            widget_families_mentioned=widget_families_mentioned,
            conversation_stage=conversation_stage,
            needs_immediate_action=needs_immediate_action,
            metadata=metadata or {}
        )
        
        # Add suggested_title to metadata if provided
        if suggested_title:
            report.metadata["suggested_title"] = suggested_title
        
        # Store for agent network (Convex stores it)
        result = await store_a2a_note(
            agent_id="chat",
            report=report.model_dump()
        )
        
        # LAW #2: Use .success attribute, NOT .get("success")
        if result.success:
            logger.info(
                f"[ChatA2A] ✅ Report stored | "
                f"Promises: {len(chat_promised)} | "
                f"Widgets: {widget_families_mentioned} | "
                f"Action needed: {needs_immediate_action}"
            )
            return "✓ Report sent to agent network"
        else:
            # LAW #2: Use .error attribute, NOT .get('error')
            logger.error(f"[ChatA2A] Failed to store report: {result.error}")
            return "✗ Failed to send report (will retry)"
            
    except Exception as e:
        logger.error(f"[ChatA2A] Error: {e}", exc_info=True)
        # Don't fail chat on A2A error
        return "✗ Failed to send report (non-blocking)"

