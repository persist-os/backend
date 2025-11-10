"""
Context Builder for Project Widget Generation

Extracts context preparation logic from runner.py to reduce file size and improve maintainability.
"""

import logging
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)


def prepare_fingerprint_context(
    assignment_fingerprint: Dict[str, Any],
    project_id: str,
    fingerprint_id: str,
    user_preferences: Optional[Dict[str, Any]] = None
) -> str:
    """
    Prepare structured context from assignment fingerprint.
    
    Args:
        assignment_fingerprint: Complete fingerprint data
        project_id: Project ID
        fingerprint_id: Fingerprint ID
        user_preferences: Optional user preferences
        
    Returns:
        Formatted context string for LLM
    """
    logger.info(f"[ContextBuilder] Building context for project {project_id}")
    
    context_parts = [
        _build_header(project_id, fingerprint_id, assignment_fingerprint),
        _build_characteristics(assignment_fingerprint),
        _build_working_style(assignment_fingerprint),
        _build_intentions(assignment_fingerprint),
        _build_growth_areas(assignment_fingerprint),
        _build_timeline(assignment_fingerprint),
        _build_deliverables(assignment_fingerprint),
        _build_interface_prefs(assignment_fingerprint),
        _build_constraints(assignment_fingerprint),
        _build_dimensions(assignment_fingerprint),
        _build_user_prefs(user_preferences)
    ]
    
    # Filter out empty sections
    context = "\n\n".join(part for part in context_parts if part)
    
    logger.info(f"[ContextBuilder] Generated {len(context)} chars of context")
    return context


def _build_header(project_id: str, fingerprint_id: str, fp: Dict[str, Any]) -> str:
    """Build context header with basic project info."""
    return f"""PROJECT ID: {project_id}
FINGERPRINT ID: {fingerprint_id}
PROJECT NAME: {fp.get('name', 'Unknown')}
PROJECT DESCRIPTION: {fp.get('description', 'No description')}"""


def _build_characteristics(fp: Dict[str, Any]) -> str:
    """Build project characteristics section."""
    return f"""PROJECT CHARACTERISTICS:
- Domain: {fp.get('domain', 'Unknown')}
- Complexity Level: {fp.get('complexity_level', 'Unknown')}
- Collaboration Style: {fp.get('collaboration_style', 'Unknown')}
- Time Horizon: {fp.get('time_horizon', 'Unknown')}
- Primary Pattern: {fp.get('primary_pattern', 'Unknown')}"""


def _build_working_style(fp: Dict[str, Any]) -> str:
    """Build working style section."""
    working_style = fp.get('working_style', [])
    if not working_style:
        return ""
    
    lines = ["WORKING STYLE:"]
    lines.extend(f"- {style}" for style in working_style)
    return "\n".join(lines)


def _build_intentions(fp: Dict[str, Any]) -> str:
    """Build project intentions section."""
    return f"""PROJECT INTENTIONS:
- Core Intention: {fp.get('core_intention', 'Not specified')}
- Success Vision: {fp.get('success_vision', 'Not specified')}
- Value Creation: {fp.get('value_creation', 'Not specified')}"""


def _build_growth_areas(fp: Dict[str, Any]) -> str:
    """Build personal growth areas section."""
    personal_growth = fp.get('personal_growth', [])
    if not personal_growth:
        return ""
    
    lines = ["PERSONAL GROWTH AREAS:"]
    lines.extend(f"- {growth}" for growth in personal_growth)
    return "\n".join(lines)


def _build_timeline(fp: Dict[str, Any]) -> str:
    """Build timeline information section."""
    lines = [
        "TIMELINE INFORMATION:",
        f"- Natural Rhythm: {fp.get('natural_rhythm', 'Unknown')}",
        f"- Flexibility Preference: {fp.get('flexibility_preference', 'Unknown')}"
    ]
    
    key_phases = fp.get('key_phases', [])
    if key_phases:
        lines.append("- Key Phases:")
        for phase in key_phases:
            lines.append(f"  * {phase.get('name', 'Unknown')}: {phase.get('essence', 'No description')}")
    
    return "\n".join(lines)


def _build_deliverables(fp: Dict[str, Any]) -> str:
    """Build deliverables section."""
    parts = []
    
    tangible = fp.get('tangible_deliverables', [])
    if tangible:
        parts.append("TANGIBLE DELIVERABLES:")
        parts.extend(f"- {d}" for d in tangible)
    
    intangible = fp.get('intangible_benefits', [])
    if intangible:
        if parts:
            parts.append("")
        parts.append("INTANGIBLE BENEFITS:")
        parts.extend(f"- {b}" for b in intangible)
    
    return "\n".join(parts) if parts else ""


def _build_interface_prefs(fp: Dict[str, Any]) -> str:
    """Build interface preferences section."""
    lines = [
        "INTERFACE PREFERENCES:",
        f"- Cognitive Load: {fp.get('cognitive_load_preference', 'Unknown')}",
        f"- Information Density: {fp.get('information_density', 'Unknown')}",
        f"- Feedback Frequency: {fp.get('feedback_frequency', 'Unknown')}"
    ]
    
    motivation_style = fp.get('motivation_style', [])
    if motivation_style:
        lines.append("- Motivation Styles:")
        lines.extend(f"  * {style}" for style in motivation_style)
    
    return "\n".join(lines)


def _build_constraints(fp: Dict[str, Any]) -> str:
    """Build constraints and dependencies section."""
    parts = []
    
    user_constraints = fp.get('user_constraints', [])
    if user_constraints:
        parts.append("USER CONSTRAINTS:")
        parts.extend(f"- {c}" for c in user_constraints)
    
    external_deps = fp.get('external_dependencies', [])
    if external_deps:
        if parts:
            parts.append("")
        parts.append("EXTERNAL DEPENDENCIES:")
        parts.extend(f"- {d}" for d in external_deps)
    
    return "\n".join(parts) if parts else ""


def _build_dimensions(fp: Dict[str, Any]) -> str:
    """Build dynamic dimensions section."""
    dimensions = fp.get('dynamic_dimensions', [])
    if not dimensions:
        return ""
    
    lines = ["DYNAMIC DIMENSIONS:"]
    for dim in dimensions:
        lines.append(f"- {dim.get('dimension_name', 'Unknown')}: {dim.get('dimension_type', 'Unknown')}")
    
    return "\n".join(lines)


def _build_user_prefs(user_preferences: Optional[Dict[str, Any]]) -> str:
    """Build user preferences section."""
    if not user_preferences:
        return ""
    
    lines = ["USER PREFERENCES:"]
    lines.extend(f"- {key}: {value}" for key, value in user_preferences.items())
    return "\n".join(lines)

