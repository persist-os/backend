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
    project_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_id: str
) -> ProjectWidgetsResponse:
    """
    Generate ONE widget family based on identified need.
    
    Args:
        widget_need: Need assessment from orchestrator (type, priority, rationale)
        project_fingerprint: Project context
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
        
        # Build agent input with ONLY what's needed for this widget
        agent_input = _format_single_widget_input(
            widget_need=widget_need,
            project_fingerprint=project_fingerprint,
            project_id=project_id,
            fingerprint_id=fingerprint_id
        )
        
        # Generate single widget family with STRUCTURED OUTPUT SCHEMA
        result = await run_agent(
            user_id=user_id,
            input=agent_input,
            agent_type="project_widgets",
            project_id=project_id,
            output_schema=WidgetFamily,  # ✅ ENFORCE CORRECT JSON FORMAT
            stream=False
        )
        
        # Parse single widget family
        widget_family = _parse_single_widget(result)
        
        if not widget_family:
            raise ValueError("Agent did not generate a valid widget family")
        
        # Save to Convex (single widget)
        widgets_id = await _save_single_widget(
            widget_family=widget_family,
            project_id=project_id,
            fingerprint_id=fingerprint_id,
            user_id=user_id
        )
        
        widget_type = widget_family.get('widget_type') or widget_family.get('family_type')
        logger.info(
            f"[SingleWidget] ✅ Created {widget_type} "
            f"(widgets_id: {widgets_id})"
        )
        
        return ProjectWidgetsResponse(
            success=True,
            widgets_id=widgets_id,
            metadata={
                "generated_at": datetime.now().isoformat(),
                "project_id": project_id,
                "fingerprint_id": fingerprint_id,
                "user_id": user_id,
                "widget_type": widget_family.get("family_type"),
                "single_widget_mode": True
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
    project_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: Optional[str]
) -> str:
    """Format agent input for single widget generation."""
    
    context = prepare_fingerprint_context(
        project_fingerprint=project_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id or "unknown"
    )
    
    return f"""Generate ONE widget family to address this specific need:

WIDGET NEED:
- Type: {widget_need.get('widget_type')}
- Priority: {widget_need.get('priority')}
- Rationale: {widget_need.get('rationale')}

PROJECT CONTEXT:
{context}

INSTRUCTIONS:
1. Generate ONLY the requested widget type
2. Include complete config with all required fields
3. NO artifacts (widgets will create those themselves)
4. Focus on addressing the specific need identified

Return a single widget family configuration."""


def _parse_single_widget(run_output: Any) -> Optional[Dict[str, Any]]:
    """
    Parse agent output to extract single widget family.
    
    With output_schema=WidgetFamily, agent returns a Pydantic model directly.
    This eliminates JSON parsing errors.
    """
    try:
        # Extract content from run_output (AgentInvocationResult)
        if hasattr(run_output, 'run_output') and hasattr(run_output.run_output, 'content'):
            content = run_output.run_output.content
        elif hasattr(run_output, 'content'):
            content = run_output.content
        else:
            logger.error(f"[SingleWidget] Unexpected run_output structure: {type(run_output)}")
            return None
        
        # If output_schema was used, content is a Pydantic WidgetFamily instance
        if isinstance(content, WidgetFamily):
            logger.info(f"[SingleWidget] ✅ Received structured WidgetFamily from agent")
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
    
    # Build widgets_data dict in the format create_project_widgets expects
    widgets_data = {
        "projectId": project_id,
        "fingerprintId": fingerprint_id,
        "userId": user_id,
        "widgets": [widget_family],  # ✅ Convex expects "widgets", not "widgetFamilies"
        "generated_at": datetime.now().isoformat()
    }
    
    # create_project_widgets returns widgets_id directly (string)
    widgets_id = await create_project_widgets(widgets_data)
    
    logger.info(f"[SingleWidget] Saved with ID: {widgets_id}")
    
    return widgets_id


# ============================================================================
# DEPRECATED: Batch generation entry point (kept for testing only)
# ============================================================================

async def generate_and_save_project_widgets(
    project_fingerprint: Dict[str, Any],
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
            "rationale": "Default widget for manual testing"
        },
        project_fingerprint=project_fingerprint,
        project_id=project_id,
        fingerprint_id=fingerprint_id,
        user_id=user_id
    )
