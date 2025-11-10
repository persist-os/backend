"""
Widget Context Builder

Builds comprehensive context for widget execution including:
- Vector search results (relevant notes/content)
- Widget-specific prompts (generated from roster)
- Project fingerprint (latest version)
- Recent conversation messages

This is the SINGLE SOURCE for widget execution context.
"""
import logging
from typing import Dict, Any, List, Optional
import json

from app.convex_toolkit.api.project_widgets_convex import get_widget
from app.convex_toolkit.api.project_fingerprint import get_fingerprint_by_project
from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile

logger = logging.getLogger(__name__)


async def build_widget_context(
    widget_id: str,
    project_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Build complete context for widget execution.
    
    Returns everything a widget needs to execute well:
    - Specialized prompts (generated from roster)
    - Relevant content (vector search - placeholder for now)
    - Project fingerprint (latest)
    - Recent conversation (placeholder for now)
    
    Args:
        widget_id: Widget to build context for
        project_id: Project ID
        user_id: User ID
    
    Returns:
        Dict with all context components
    """
    try:
        logger.info(f"[WIDGET_CONTEXT] Building context for widget {widget_id}")
        
        # 1. Get widget configuration
        widget_response = await get_widget(widget_id, user_id)
        if not widget_response.success:
            logger.error(f"[WIDGET_CONTEXT] Failed to get widget: {widget_response.error}")
            return {"success": False, "error": "Widget not found"}
        
        widget = widget_response.data
        
        # 2. Generate widget-specific prompts
        prompts = await _generate_widget_prompts(widget, user_id)
        
        # 3. Get relevant content via vector search (placeholder for now)
        relevant_content = await _get_relevant_content(
            widget=widget,
            project_id=project_id,
            user_id=user_id
        )
        
        # 4. Get current project fingerprint
        fingerprint = await get_fingerprint_by_project(project_id)
        
        # 5. Get recent conversation messages (placeholder for now)
        recent_messages = []
        
        context = {
            "success": True,
            "prompts": prompts,
            "relevant_content": relevant_content,
            "fingerprint": fingerprint,
            "recent_messages": recent_messages,
            "widget": {
                "id": widget_id,
                "title": widget.get("title"),
                "mission": widget.get("familyIdentity", {}).get("mission"),
                "capabilities": widget.get("capabilities", [])
            }
        }
        
        logger.info(f"[WIDGET_CONTEXT] Context built successfully")
        return context
        
    except Exception as e:
        logger.error(f"[WIDGET_CONTEXT] Exception: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


async def _generate_widget_prompts(
    widget: Dict[str, Any],
    user_id: str
) -> Dict[str, str]:
    """
    Generate specialized prompts for widget from its roster.
    
    Uses the widget's familyIdentity and agentRoster to create
    tailored system and instruction prompts.
    
    Args:
        widget: Widget configuration
        user_id: User ID
    
    Returns:
        Dict with 'system' and 'instructions' prompts
    """
    try:
        family_identity = widget.get("familyIdentity", {})
        family_name = family_identity.get("familyName", "Widget")
        mission = family_identity.get("mission", "Execute tasks")
        collaboration_style = family_identity.get("collaborationStyle", "")
        quality_standard = family_identity.get("qualityStandard", "")
        agent_roster = family_identity.get("agentRoster", [])
        
        # Build agent roster description
        roster_desc = ""
        for agent in agent_roster:
            role = agent.get("roleName", "Agent")
            responsibilities = agent.get("responsibilities", "")
            personality = agent.get("personality", "")
            roster_desc += f"\n- **{role}** ({personality}): {responsibilities}"
        
        if not roster_desc:
            roster_desc = "\n- General execution agent"
        
        # Generate prompts using LLM
        generation_prompt = f"""
Generate specialized prompts for this widget family:

WIDGET IDENTITY:
- Family Name: {family_name}
- Mission: {mission}
- Collaboration Style: {collaboration_style}
- Quality Standard: {quality_standard}

AGENT ROSTER:
{roster_desc}

TASK:
Generate two specialized prompts for this widget's execution:

1. SYSTEM PROMPT (150-200 words):
   - Define the widget's specific role and identity
   - Reference the family mission
   - Explain the expected outputs (artifacts)
   - Mention collaboration style if relevant
   - Set quality expectations

2. INSTRUCTIONS (200-300 words):
   - Step-by-step execution guidelines
   - How to leverage the agent roster effectively
   - When to CREATE vs UPDATE artifacts
   - Quality standards and validation
   - Error handling approach
   - Edge cases to consider

IMPORTANT:
- Make prompts SPECIFIC to this widget's mission
- Reference the roster roles naturally
- Include concrete examples if helpful
- Keep tone professional but conversational
- Focus on autonomous execution (user is not available)

Return as JSON with exactly this format:
{{
  "system": "Your system prompt here...",
  "instructions": "Your detailed instructions here..."
}}
"""
        
        context = ContextProfile(user_id=user_id)
        
        result = await run_agent(
            agent_type="prompt_generator",
            user_id=user_id,
            context=context,
            input_text=generation_prompt,
            response_format="json_object"
        )
        
        if result.get("success"):
            prompts = json.loads(result.get("response", "{}"))
            logger.info(f"[WIDGET_CONTEXT] Generated prompts for {family_name}")
            return prompts
        else:
            # Fallback to basic prompts
            logger.warning(f"[WIDGET_CONTEXT] Prompt generation failed, using fallback")
            return _generate_fallback_prompts(family_name, mission, roster_desc)
            
    except Exception as e:
        logger.error(f"[WIDGET_CONTEXT] Prompt generation error: {e}", exc_info=True)
        family_name = widget.get("familyIdentity", {}).get("familyName", "Widget")
        mission = widget.get("familyIdentity", {}).get("mission", "Execute tasks")
        return _generate_fallback_prompts(family_name, mission, "")


def _generate_fallback_prompts(
    family_name: str,
    mission: str,
    roster_desc: str
) -> Dict[str, str]:
    """
    Generate basic fallback prompts when LLM generation fails.
    
    Args:
        family_name: Widget family name
        mission: Widget mission
        roster_desc: Agent roster description
    
    Returns:
        Dict with basic system and instructions prompts
    """
    system = f"""You are the {family_name} widget family in HeyContext.

Your Mission: {mission}

Your role is to autonomously execute this mission and deliver high-quality results. You work independently while the user is away."""

    instructions = f"""Execution Guidelines:

1. Analyze the project context and fingerprint
2. Decide what artifacts to create or update
3. Execute your mission: {mission}
4. Deliver complete, review-ready results

{roster_desc if roster_desc else ''}

Quality Standards:
- Be thorough and accurate
- Create well-structured artifacts
- Update existing artifacts when appropriate
- Explain your reasoning clearly
"""
    
    return {
        "system": system.strip(),
        "instructions": instructions.strip()
    }


async def _get_relevant_content(
    widget: Dict[str, Any],
    project_id: str,
    user_id: str
) -> List[Dict[str, Any]]:
    """
    Get relevant content for widget using vector search.
    
    Uses widget's mission as search query to find relevant
    notes and content for execution.
    
    PLACEHOLDER: Vector search integration coming soon.
    For now, returns empty list.
    
    Args:
        widget: Widget configuration
        project_id: Project ID
        user_id: User ID
    
    Returns:
        List of relevant content items
    """
    try:
        # Get widget mission for search query
        mission = widget.get("familyIdentity", {}).get("mission", "")
        
        if not mission:
            logger.debug(f"[WIDGET_CONTEXT] No mission found for vector search")
            return []
        
        # TODO: Implement vector search with project filter
        # This will be added in a future task
        # from app.agents.shared_services.vector_search_service import search_by_project
        # results = await search_by_project(
        #     query=mission,
        #     project_id=project_id,
        #     user_id=user_id,
        #     limit=5
        # )
        
        logger.debug(f"[WIDGET_CONTEXT] Vector search placeholder - will add in future")
        return []
        
    except Exception as e:
        logger.error(f"[WIDGET_CONTEXT] Vector search error: {e}")
        return []

