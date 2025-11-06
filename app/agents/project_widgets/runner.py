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
            project_fingerprint=project_fingerprint
        )
        
        # Generate single widget family
        result = await run_agent(
            user_id=user_id,
            input=agent_input,
            agent_type="project_widgets",
            project_id=project_id,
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
        
        logger.info(
            f"[SingleWidget] ✅ Created {widget_family.get('family_type')} "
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
    project_fingerprint: Dict[str, Any]
) -> str:
    """Format agent input for single widget generation."""
    
    context = prepare_fingerprint_context(project_fingerprint)
    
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
    """Parse agent output to extract single widget family."""
    
    try:
        # Get text from run output
        if hasattr(run_output, 'content'):
            text = run_output.content
        elif hasattr(run_output, 'text'):
            text = run_output.text
        elif isinstance(run_output, str):
            text = run_output
        else:
            text = str(run_output)
        
        # Repair and parse JSON
        parsed = repair_and_parse_json(text)
        
        if not parsed:
            logger.error(f"[SingleWidget] Failed to parse widget JSON")
            return None
        
        # Extract widget family (handle various response formats)
        widget_family = None
        
        if isinstance(parsed, dict):
            if "widget_family" in parsed:
                widget_family = parsed["widget_family"]
            elif "family_type" in parsed:
                widget_family = parsed
            elif "widget_families" in parsed and parsed["widget_families"]:
                # Agent returned list, take first one
                widget_family = parsed["widget_families"][0]
        
        if not widget_family:
            logger.error(f"[SingleWidget] No valid widget family in parsed output")
            return None
        
        # Validate required fields
        if not widget_family.get("family_type"):
            logger.error(f"[SingleWidget] Missing family_type in widget")
            return None
        
        logger.info(f"[SingleWidget] Parsed: {widget_family.get('family_type')}")
        return widget_family
        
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
    
    logger.info(f"[SingleWidget] Saving {widget_family.get('family_type')} to Convex...")
    
    response = await create_project_widgets(
        project_id=project_id,
        fingerprint_id=fingerprint_id,
        user_id=user_id,
        widget_families=[widget_family],  # List of one
        generated_at=datetime.now().isoformat()
    )
    
    if not response.success:
        raise Exception(f"Failed to save widget: {response.error}")
    
    widgets_id = response.data.get("widgets_id")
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
