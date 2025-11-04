"""
Project Discovery Agent - Live Conversation Facilitator

Conducts natural, engaging conversations that gradually uncover deep insights 
about users' working styles, goals, and project characteristics.

Migrated to use run_agent() API directly - no manual invocation creation needed.
"""

from app.models.project_discovery_models import ProjectFingerprint
from typing import Dict, Optional
from agno.utils.log import logger


def _format_fingerprint_for_context(fingerprint: Optional[ProjectFingerprint]) -> str:
    """
    Format current fingerprint state showing FILLED vs EMPTY fields clearly.
    
    This helps the discovery agent see what gaps remain and ask strategic questions.
    
    Args:
        fingerprint: Current fingerprint data
        
    Returns:
        Formatted string showing filled and empty fields by category
    """
    if not fingerprint:
        return """📋 FINGERPRINT STATUS: Fresh start - all fields empty!

**Your mission**: Ask questions to discover:
- Project basics (domain, type, timeline)
- How they work (style, rhythm, decision-making)
- What success looks like (goals, vision, impact)
- What they need (deliverables, support, feedback)"""
    
    # Group fields by strategic category - using actual Pydantic model fields
    categories = {
        "Project Basics": ["domain", "complexity_level", "collaboration_style", "time_horizon", "primary_pattern"],
        "Working Style": ["working_style", "decision_making", "energy_patterns", "natural_rhythm"],
        "Goals & Impact": ["core_intention", "success_vision", "value_creation", "personal_growth"],
        "Deliverables & Timeline": ["tangible_deliverables", "intangible_benefits", "measurement_approach", "flexibility_preference"],
        "Support Needs": ["cognitive_load_preference", "information_density", "motivation_style", "feedback_frequency"]
    }
    
    filled_count = 0
    empty_count = 0
    formatted_parts = []
    
    for category, fields in categories.items():
        filled_fields = []
        empty_fields = []
        
        for field in fields:
            value = getattr(fingerprint, field, None)
            
            # Check if field has meaningful data
            has_data = False
            if value is not None:
                if isinstance(value, str) and value.strip():
                    has_data = True
                elif isinstance(value, list) and len(value) > 0:
                    has_data = True
                elif isinstance(value, (int, float)) and value != 0:
                    has_data = True
                elif isinstance(value, dict) and len(value) > 0:
                    has_data = True
            
            if has_data:
                filled_count += 1
                # Show filled fields with their values (truncated for readability)
                if isinstance(value, list):
                    display_value = ', '.join(str(v) for v in value[:3])
                    if len(value) > 3:
                        display_value += "..."
                elif isinstance(value, str) and len(value) > 60:
                    display_value = value[:60] + "..."
                else:
                    display_value = str(value)
                filled_fields.append(f"  ✅ {field}: {display_value}")
            else:
                empty_count += 1
                empty_fields.append(f"  ⬜ {field}")
        
        # Format category with filled first, then empty
        if filled_fields or empty_fields:
            category_lines = [f"**{category}:**"]
            if filled_fields:
                category_lines.extend(filled_fields)
            if empty_fields:
                category_lines.extend(empty_fields)
            formatted_parts.append("\n".join(category_lines))
    
    # Add completion summary at top
    total_fields = filled_count + empty_count
    completion_pct = int((filled_count / total_fields * 100)) if total_fields > 0 else 0
    
    header = f"""📋 FINGERPRINT STATUS: {filled_count}/{total_fields} fields filled ({completion_pct}%)

🎯 **Target**: 75%+ completion (need {max(0, int(total_fields * 0.75) - filled_count)} more fields)
🎬 **Strategy**: Focus questions on EMPTY fields (⬜) below

"""
    
    if formatted_parts:
        return header + "\n\n".join(formatted_parts)
    else:
        return header + "No data captured yet - start asking questions!"
