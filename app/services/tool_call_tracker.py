"""
Tool Call Tracking Service

Tracks which tools were called during agent runs to enable:
- Debugging: "Why did orchestrator create THIS widget?" → trace to specific tool calls
- Analytics: "Which tools are most effective?"
- Optimization: "Are agents calling tools unnecessarily?"

Pattern: LAW I (COPY) - Replicated from context_usage_tracker.py (95% structural match)
Gold Standard: backend/app/services/context_usage_tracker.py
Convex Integration: Follows Pattern 2 (Backend-to-Convex Bridge) from patterns.md
"""

import logging
from typing import List, Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


def _infer_session_type(session_id: str) -> str:
    """Infer session type from ID prefix."""
    if session_id.startswith("conv_") or "conversation" in session_id:
        return "conversation"
    elif session_id.startswith("proj_") or "project" in session_id:
        return "project"
    elif session_id.startswith("widget_"):
        return "widget"
    else:
        return "unknown"


class ToolCallTracker:
    """Tracks tool call usage across all agent types."""
    
    @staticmethod
    async def track_tool_calls(
        user_id: str,
        agent_type: str,        # "orchestrator", "chat", "widget_generator"
        run_id: str,            # From RunOutput.run_id
        session_id: str,        # conversation_id, project_id, widget_id
        tool_calls: List[Any],  # From RunOutput.tool_calls (raw agno objects)
        engagement_score: Optional[float] = None
    ) -> bool:
        """
        Track which tools were called during an agent run.
        
        Args:
            user_id: User ID
            agent_type: Type of agent (orchestrator, chat, widget_generator)
            run_id: Run ID from AgnoRunEvents
            session_id: Session identifier (conversation_id, project_id, widget_id)
            tool_calls: List of tool call objects from RunOutput
            engagement_score: Optional engagement score for MAB learning
            
        Returns:
            bool: True if tracking succeeded, False otherwise
        """
        try:
            # Extract tool calls with metadata
            tools_called = []
            
            for idx, tool_call in enumerate(tool_calls):
                tool_name = getattr(tool_call, 'name', 'unknown')
                tool_args = getattr(tool_call, 'arguments', {})
                tool_result = getattr(tool_call, 'result', None)
                tool_error = getattr(tool_call, 'error', None)
                
                tool_data = {
                    "toolName": tool_name,
                    "callOrder": idx + 1,
                    "success": tool_error is None,
                }
                # Only add optional fields if they exist (Convex v.optional requires undefined, not null)
                if tool_args:
                    tool_data["toolArgs"] = tool_args
                if tool_result is not None:
                    tool_data["toolResult"] = str(tool_result)  # Convert to string for storage
                if tool_error:
                    tool_data["errorMessage"] = str(tool_error)
                
                tools_called.append(tool_data)
            
            # If no tools called, don't save empty log
            if not tools_called:
                logger.debug(f"[ToolCallTracker] No tools called - user: {user_id}")
                return True
            
            # Calculate metrics
            total_tools = len(tools_called)
            successful_calls = len([t for t in tools_called if t["success"]])
            failed_calls = total_tools - successful_calls
            
            # Save to Convex
            payload = {
                "userId": user_id,
                "agentType": agent_type,
                "runId": run_id,
                "sessionId": session_id,
                "sessionType": _infer_session_type(session_id),
                "toolsCalled": tools_called,
                "totalToolsCalled": total_tools,
                "successfulCalls": successful_calls,
                "failedCalls": failed_calls,
            }
            # Only include engagementScore if it exists (optional field)
            if engagement_score is not None:
                payload["engagementScore"] = engagement_score
            
            result = await call_convex_api(
                path="api/tools/track_calls",
                method="POST",
                args=payload
            )
            
            response = unwrap_convex_response(result, context="tool_call_tracking")
            
            if response.success:
                logger.info(
                    f"[ToolCallTracker] ✅ Tracked {len(tools_called)} tools | "
                    f"{agent_type}:{session_id} | user: {user_id}"
                )
                return True
            else:
                logger.warning(f"[ToolCallTracker] ❌ Tracking failed: {response.error}")
                return False
                
        except Exception as e:
            logger.error(f"[ToolCallTracker] Error tracking tool calls: {str(e)}", exc_info=True)
            return False
    
    @staticmethod
    async def update_engagement_score(
        log_id: str,
        engagement_score: float
    ) -> bool:
        """
        Update engagement score for a tool call log after it's computed.
        
        Used by MAB learning to correlate tool usage with engagement.
        
        Args:
            log_id: Convex ID of the tool call log
            engagement_score: Engagement score (0-1)
            
        Returns:
            bool: True if update succeeded, False otherwise
        """
        try:
            result = await call_convex_api(
                path="api/tools/update_engagement",
                method="POST",
                args={
                    "logId": log_id,
                    "engagementScore": engagement_score
                }
            )
            
            response = unwrap_convex_response(result, context="tool_call_engagement_update")
            
            if response.success:
                logger.debug(f"[ToolCallTracker] Updated engagement score: {engagement_score:.2f} | log: {log_id}")
                return True
            else:
                logger.warning(f"[ToolCallTracker] Engagement update failed: {response.error}")
                return False
                
        except Exception as e:
            logger.error(f"[ToolCallTracker] Error updating engagement score: {str(e)}", exc_info=True)
            return False


# Singleton instance
tool_call_tracker = ToolCallTracker()

