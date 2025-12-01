"""
Project Widgets Agent Runner - SINGLE WIDGET MODE ONLY

Clean, minimal runner for ONE widget family at a time.
- NO batch generation
- NO artifact shells (widgets create/update artifacts themselves)
- NO legacy complexity
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.project_widgets import ProjectWidgetsResponse
from app.models.widget_family import WidgetFamily
from app.convex_toolkit.api.project_widgets_convex import create_project_widgets
from app.agents.project_widgets.context_builder import prepare_fingerprint_context
from app.utility.json_repair import repair_and_parse_json

logger = logging.getLogger(__name__)


async def generate_single_widget_family(
    widget_need: Dict[str, Any],
    assignment_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str
) -> ProjectWidgetsResponse:
    """
    Generate ONE widget family based on identified need.
    
    Orchestrator → Widget Generator communication:
    - Orchestrator drives the VISION (via widget_need and orchestrator_vision)
    - Widget generator figures out the DETAILS (agent roster, config, structure)
    
    Args:
        widget_need: Need assessment from orchestrator (type, priority, rationale, orchestrator_vision)
        assignment_fingerprint: Assignment context (not just project)
        project_id: Project ID
        fingerprint_id: Fingerprint ID
        user_id: User ID
    
    Returns:
        ProjectWidgetsResponse with single widget family
    """
    try:
        logger.info(
            f"[SingleWidget] Generating {widget_need.get('widget_type')} "
            f"for project {project_id}"
        )
        
        # Build agent input with assignment context and orchestrator's vision
        agent_input = _format_single_widget_input(
            widget_need=widget_need,
            assignment_fingerprint=assignment_fingerprint,
            project_id=project_id,
            fingerprint_id=fingerprint_id
        )
        
        # Generate single widget family with STRUCTURED OUTPUT SCHEMA
        # ✅ PROPER agent_factory.py usage: run_agent with all context
        result = await run_agent(
            user_id=user_id,
            input=agent_input,
            agent_type="project_widgets",
            project_id=project_id,
            output_schema=WidgetFamily,  # ✅ ENFORCE CORRECT JSON FORMAT
            stream=False,
            # Pass additional context for telemetry and tracking
            widget_config={"widget_type": widget_need.get("widget_type")},
            template_context={
                "orchestrator_vision": widget_need.get("orchestrator_vision"),
                "capabilities": widget_need.get("capabilities", [])
            }
        )
        
        # Parse single widget family
        widget_family = _parse_single_widget(result)
        
        if not widget_family:
            raise ValueError("Agent did not generate a valid widget family")
        
        # ✅ PHASE 3: Pass assigned_tool from widget_need to widget_family
        # Store in widget_family using schema field (assignedTool in camelCase for Convex)
        if widget_need.get('assigned_tool'):
            widget_family['assignedTool'] = widget_need['assigned_tool']  # Use camelCase for Convex
            logger.info(f"[SingleWidget] Assigned tool from orchestrator: {widget_need['assigned_tool']}")
        
        # Save to Convex (single widget)
        save_result = await _save_single_widget(
            widget_family=widget_family,
            project_id=project_id,
            fingerprint_id=fingerprint_id,
            user_id=user_id
        )
        
        # Extract layout ID and widget ID from save result
        widgets_id = save_result.get("layoutId") if isinstance(save_result, dict) else save_result
        widget_id = save_result.get("widgetId") if isinstance(save_result, dict) else None
        
        widget_type = widget_family.get('widget_type') or widget_family.get('family_type')
        logger.info(
            f"[SingleWidget] ✅ Created {widget_type} "
            f"(layout_id: {widgets_id}, widget_id: {widget_id})"
        )
        
        return ProjectWidgetsResponse(
            success=True,
            widgets_id=widgets_id,  # Layout ID from Convex
            widget_id=widget_id,  # Actual widget ID (Convex ID)
            metadata={
                "generated_at": datetime.now().isoformat(),
                "project_id": project_id,
                "fingerprint_id": fingerprint_id,
                "user_id": user_id,
                "widget_type": widget_family.get("family_type"),
                "single_widget_mode": True,
                "orchestrator_driven": bool(widget_need.get("orchestrator_vision"))
            }
        )
        
    except Exception as e:
        logger.error(f"[SingleWidget] FAILED: {e}", exc_info=True)
        return ProjectWidgetsResponse(
            success=False,
            error=str(e),
            metadata={
                "generated_at": datetime.now().isoformat(),
                "project_id": project_id,
                "widget_need": widget_need
            }
        )


def _format_single_widget_input(
    widget_need: Dict[str, Any],
    assignment_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: Optional[str]
) -> str:
    """
    Format agent input for single widget generation.
    
    Orchestrator → Widget Generator Communication:
    - Orchestrator provides VISION (what and why)
    - Widget generator provides DETAILS (how and structure)
    """
    
    # Use assignment fingerprint
    context = prepare_fingerprint_context(
        assignment_fingerprint=assignment_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id or "unknown"
    )
    
    orchestrator_vision = widget_need.get('orchestrator_vision', '')
    orchestrator_section = f"""

ORCHESTRATOR'S VISION:
{orchestrator_vision}

The orchestrator analyzed the conversation and determined this widget is needed.
Your job: Design the widget family structure to fulfill this vision.
""" if orchestrator_vision else ""
    
    return f"""Generate ONE widget family to address this specific need:

WIDGET NEED:
- Type: {widget_need.get('widget_type')}
- Priority: {widget_need.get('priority')}
- Mission: {widget_need.get('rationale')}
- Capabilities: {', '.join(widget_need.get('capabilities', []))}
{orchestrator_section}
ASSIGNMENT CONTEXT:
{context}

INSTRUCTIONS:
1. Generate ONLY the requested widget type
2. Design agent roster (roles, personalities, responsibilities)
3. Configure family identity (mission, collaboration style, quality standards)
4. Include complete config with all required fields
5. NO artifacts (widgets will create those themselves during execution)
6. Focus on fulfilling the orchestrator's vision with intelligent design

The orchestrator drives WHAT and WHY.
You design HOW (structure, agents, coordination).

Return a single widget family configuration."""


def _parse_single_widget(run_output: Any) -> Optional[Dict[str, Any]]:
    """
    Parse agent output to extract single widget family.
    
    With output_schema=WidgetFamily, agent returns a Pydantic model directly.
    This eliminates JSON parsing errors.
    """
    try:
        # Extract structured output using centralized function
        from app.utils.structured_output import get_structured_output
        content = get_structured_output(run_output, WidgetFamily)
        
        if content:
            logger.info(f"[SingleWidget] ✅ Received structured WidgetFamily from agent")
            # Convert Pydantic model to dict (use by_alias=True for camelCase)
            widget_family = content.model_dump(by_alias=True)
            widget_type = widget_family.get('widgetType') or widget_family.get('widget_type')
            logger.info(f"[SingleWidget] Parsed: {widget_type}")
            return widget_family
        
        # Fallback: Try to extract content manually if centralized function didn't find it
        if hasattr(run_output, 'run_output') and hasattr(run_output.run_output, 'content'):
            content = run_output.run_output.content
        elif hasattr(run_output, 'content'):
            content = run_output.content
        else:
            logger.error(f"[SingleWidget] Unexpected run_output structure: {type(run_output)}")
            return None
        
        # If output_schema was used, content is a Pydantic WidgetFamily instance
        if isinstance(content, WidgetFamily):
            logger.info(f"[SingleWidget] ✅ Received structured WidgetFamily from agent (fallback)")
            # Convert Pydantic model to dict (use by_alias=True for camelCase)
            widget_family = content.model_dump(by_alias=True)
            widget_type = widget_family.get('widgetType') or widget_family.get('widget_type')
            logger.info(f"[SingleWidget] Parsed: {widget_type}")
            return widget_family
        
        # Fallback: String content (shouldn't happen with output_schema)
        if isinstance(content, str):
            logger.warning(f"[SingleWidget] Received string instead of structured output - attempting JSON repair")
            parsed = repair_and_parse_json(content)
            
            if not parsed:
                logger.error(f"[SingleWidget] Failed to parse widget JSON")
                return None
            
            # Handle various formats
            if isinstance(parsed, dict):
                if "widget_id" in parsed or "widgetId" in parsed:
                    return parsed
                elif "widget_families" in parsed and parsed["widget_families"]:
                    logger.warning("[SingleWidget] OLD batch format - using first family")
                    return parsed["widget_families"][0]
            
            logger.error(f"[SingleWidget] No valid widget family in parsed output")
            return None
        
        logger.error(f"[SingleWidget] Unexpected content type: {type(content)}")
        return None
        
    except Exception as e:
        logger.error(f"[SingleWidget] Parse error: {e}", exc_info=True)
        return None


async def _save_single_widget(
    widget_family: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str
) -> str:
    """Save single widget family to Convex."""
    
    widget_type = widget_family.get('widget_type') or widget_family.get('widgetType') or widget_family.get('family_type')
    logger.info(f"[SingleWidget] Saving {widget_type} to Convex...")
    
    # Enrich widget config with default artifact type
    from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
    
    default_artifact_type = get_default_artifact_type(widget_type)
    widget_family['defaultArtifactType'] = default_artifact_type
    
    # ✅ PHASE 3: Store assigned_tool in widget family using schema field
    # Check if assignedTool was passed (from orchestrator via widget_need)
    # Use camelCase (assignedTool) to match Convex schema
    if 'assignedTool' not in widget_family and 'assigned_tool' not in widget_family:
        # Check if it's in a nested config (backward compatibility)
        config = widget_family.get('config', {})
        if isinstance(config, dict) and 'assigned_tool' in config:
            widget_family['assignedTool'] = config['assigned_tool']
            logger.info(f"[SingleWidget] Found assigned_tool in config: {config['assigned_tool']}")
    elif 'assigned_tool' in widget_family and 'assignedTool' not in widget_family:
        # Convert snake_case to camelCase for Convex
        widget_family['assignedTool'] = widget_family.pop('assigned_tool')
        logger.info(f"[SingleWidget] Converted assigned_tool to assignedTool: {widget_family['assignedTool']}")
    
    # Also enrich agents that don't have artifactType assigned
    agent_roster = widget_family.get('agentRoster', []) or widget_family.get('agent_roster', [])
    for agent in agent_roster:
        if not agent.get('artifactType') and not agent.get('artifact_type'):
            agent['artifactType'] = default_artifact_type
            logger.info(f"[SingleWidget] Assigned default artifact type '{default_artifact_type}' to agent {agent.get('agentId')}")
        
        # ✅ CRITICAL: Remove null values for optional fields (Convex v.optional() expects undefined, not null)
        # Convex validators reject null for optional fields - they must be omitted if not set
        # Filter out null values for artifactType and toolName (they should be omitted if not set, not sent as null)
        if agent.get('artifactType') is None:
            agent.pop('artifactType', None)
            logger.debug(f"[SingleWidget] Removed null artifactType from agent {agent.get('agentId')}")
        
        if agent.get('toolName') is None or agent.get('tool_name') is None:
            agent.pop('toolName', None)
            agent.pop('tool_name', None)
            logger.debug(f"[SingleWidget] Removed null toolName from agent {agent.get('agentId')}")
    
    # ✅ CRITICAL: Remove null assignedTool (Convex v.optional() expects undefined, not null)
    # Convex validators reject null for optional fields - they must be omitted if not set
    if widget_family.get('assignedTool') is None:
        widget_family.pop('assignedTool', None)
        logger.debug(f"[SingleWidget] Removed null assignedTool from widget family")
    
    # Build widgets_data dict in the format create_project_widgets expects
    widgets_data = {
        "projectId": project_id,
        "fingerprintId": fingerprint_id,
        "userId": user_id,
        "widgets": [widget_family],  # ✅ Convex expects "widgets", not "widgetFamilies"
        # Note: No timestamps - Convex sets createdAt/updatedAt programmatically
    }
    
    # create_project_widgets returns dict with layoutId, widgetIds, and widgetId
    result = await create_project_widgets(widgets_data)
    
    logger.info(f"[SingleWidget] Saved widgets: {result}")
    
    return result  # Return full result dict with layoutId and widgetId


# ============================================================================
# DEPRECATED: Batch generation entry point (kept for testing only)
# ============================================================================

async def generate_and_save_project_widgets(
    assignment_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str,
    user_preferences: Optional[Dict[str, Any]] = None
) -> ProjectWidgetsResponse:
    """
    DEPRECATED: Batch widget generation.
    
    Use generate_single_widget_family() instead.
    This exists only for manual testing via /api/v1/project-widgets/generate.
    """
    logger.warning(
        "[runner.py] DEPRECATED batch generation called - "
        "use generate_single_widget_family() instead"
    )
    
    # Fallback: generate a single default widget for testing
    return await generate_single_widget_family(
        widget_need={
            "widget_type": "task_tracker",
            "priority": "medium",
            "rationale": "Default widget for manual testing",
            "capabilities": ["tracker", "structured_list"]
        },
        assignment_fingerprint=assignment_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id,
        user_id=user_id
    )
