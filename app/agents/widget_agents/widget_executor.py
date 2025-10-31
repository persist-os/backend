"""
Widget Executor V2 - Using Unified Agent Execution Pipeline
Demonstrates 70%+ code reduction through pipeline reuse.
"""

import logging
from typing import Dict, Any, Optional

from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.models.agent_invocation_models import AgentInvocationConfig, ContextProfile

logger = logging.getLogger(__name__)


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    execution_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Execute widget using the unified pipeline.
    
    This replaces 300+ lines with ~50 lines by leveraging:
    - Unified context enrichment
    - Built-in telemetry
    - Reusable post actions
    
    Args:
        widget_id: Widget ID
        widget_config: Widget configuration dict
        user_id: User ID
        project_id: Project ID
        execution_prompt: Optional custom prompt
    
    Returns:
        Widget execution result
    """
    try:
        logger.info(f"[WIDGET_V2] Starting - widget: {widget_id}, user: {user_id}")
        
        # Build execution prompt
        prompt = _build_widget_prompt(widget_config, execution_prompt)
        
        # Create invocation with unified pipeline configuration
        invocation = create_agent_invocation(
            user_id=user_id,
            invocation_config=AgentInvocationConfig(
                user_id=user_id,
                context_profile=ContextProfile(
                    include_user_info=True,
                    include_shards=True,
                    include_project_items=True,
                    manual_overrides={"project_id": project_id}
                ),
                telemetry_context={
                    "widgetId": widget_config.get('_id', widget_id),
                    "projectId": project_id,
                    "widgetType": widget_config.get("widget_type", "unknown"),
                    "widgetTitle": widget_config.get("title", "Widget"),
                },
                post_actions=[
                    "SaveNote",           # Creates note with AI metadata
                    "AddToProject",       # Adds to project (triggers signals)
                    "PublishBriefing",    # Publishes completion briefing
                    "ConvergenceFeedback" # Sends optimization feedback
                ]
            ),
            agent_config=AgentConfig(
                agent_type="widget_default",
                provider="azure",  # Using string instead of enum
                additional_context={
                    "widget_id": widget_id,
                    "widget_title": widget_config.get("title", "Widget"),
                    "widget_type": widget_config.get("widget_type", "unknown"),
                    "project_id": project_id
                }
            )
        )
        
        # Execute with unified pipeline (context → agent → post actions)
        result = await invocation.execute(input=prompt)
        
        # Parse output for widget-specific format
        content = result.run_output.content if hasattr(result.run_output, 'content') else str(result.run_output)
        opening_message, note_content, prompts = _parse_widget_output(content)
        
        # Get note_id from the invocation context (set by SaveNoteAction)
        note_id = getattr(invocation, '_context_cache', {}).get('note_id')
        
        logger.info(f"[WIDGET_V2] Success - widget: {widget_id}, note: {note_id}")
        
        return {
            "output_id": result.run_output.run_id or widget_id,  # Fallback to widget_id if no run_id
            "note_id": note_id,
            "prompts": prompts,
            "opening_message": opening_message
        }
        
    except Exception as e:
        logger.error(f"[WIDGET_V2] Failed: {str(e)}", exc_info=True)
        raise


def _build_widget_prompt(widget_config: Dict[str, Any], execution_prompt: Optional[str]) -> str:
    """Build minimal widget execution prompt."""
    title = widget_config.get("title", "Untitled Widget")
    description = widget_config.get("description", "No description")
    widget_type = widget_config.get("widget_type", "default")
    
    if execution_prompt:
        return f"""Execute widget with custom instructions:
Widget: {title} ({widget_type})
Description: {description}

User Instructions: {execution_prompt}

Generate: Opening Message, Note Content, and 3-5 Conversation Prompts"""
    
    return f"""Generate content for widget:
Title: {title}
Type: {widget_type}
Description: {description}

Create:
1. Opening Message (conversational starter)
2. Note Content (comprehensive, actionable)
3. Conversation Prompts (3-5 engaging questions)"""


def _parse_widget_output(content: str) -> tuple[str, str, list]:
    """Parse agent output into widget components."""
    # Simplified parsing - reuse existing logic
    opening_message = ""
    note_content = content  # Default to full content
    prompts = []
    
    # Basic section extraction
    if "# Opening Message" in content:
        parts = content.split("# Opening Message", 1)[1].split("# Note Content", 1)
        if len(parts) == 2:
            opening_message = parts[0].strip()
            remaining = parts[1]
            
            if "# Conversation Prompts" in remaining:
                note_parts = remaining.split("# Conversation Prompts", 1)
                note_content = note_parts[0].strip()
                
                # Extract prompts
                prompt_lines = note_parts[1].strip().split('\n')
                for i, line in enumerate(prompt_lines[:5]):
                    clean = line.lstrip('0123456789.)-• ').strip()
                    if clean and len(clean) > 5:
                        prompts.append({"text": clean, "priority": i + 1})
    
    # Fallback prompts
    if not prompts:
        prompts = [
            {"text": "Tell me more about this topic", "priority": 1},
            {"text": "What are the next steps?", "priority": 2},
            {"text": "How does this connect to my work?", "priority": 3}
        ]
    
    return opening_message, note_content, prompts
