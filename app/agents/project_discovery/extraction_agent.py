"""
Project Extraction Agent - Fingerprint Field Analysis & Extraction

Analyzes conversation exchanges and systematically identifies, extracts, 
and structures insights about users' working styles and project characteristics.

Uses the unified agent execution pipeline for consistent agent creation.
"""

from app.agents.agent_factory import create_agent_invocation, AgentConfig, AgentInvocation
from app.models.agent_invocation_models import AgentInvocationConfig
from app.models.project_discovery_models import FingerprintFieldUpdate, ProjectFingerprint, validate_field_name
from typing import Dict, Any, List, Optional
from agno.utils.log import logger
import json


def create_extraction_invocation(
    user_id: str,
    project_id: str,
    project_name: Optional[str],
    current_fingerprint: Optional[ProjectFingerprint],
    conversation_history: List[Dict[str, str]],
    latest_exchange: Dict[str, str]
) -> AgentInvocation:
    """
    Create extraction agent invocation with unified pipeline.
    
    Uses the unified agent execution pipeline for consistent agent creation
    and telemetry tracking.
    
    Args:
        user_id: The user's ID
        project_id: The project ID for context
        project_name: Optional project name for context
        current_fingerprint: Current fingerprint state for analysis
        conversation_history: Full conversation history
        latest_exchange: Latest user/assistant exchange to analyze
        
    Returns:
        Configured AgentInvocation instance ready for execution
    """
    try:
        logger.info(f"[create_extraction_invocation] Creating invocation for user {user_id}, project {project_id}")
        
        # Format fingerprint for extraction context
        fingerprint_str = _format_fingerprint_for_extraction(current_fingerprint)
        
        # Format conversation history for context
        conversation_str = "\n".join([
            f"**{msg['role'].title()}:** {msg['content']}" 
            for msg in (conversation_history or [])
        ]) if conversation_history else "No previous conversation"
        
        # Create invocation with unified pipeline
        invocation = create_agent_invocation(
            user_id=user_id,
            invocation_config=AgentInvocationConfig(
                user_id=user_id,
                context_profile=None,  # No enrichment needed for extraction
                telemetry_context={
                    "projectId": project_id,
                    "projectName": project_name,
                    "agentPurpose": "fingerprint_extraction"
                },
                post_actions=[]  # Extraction results handled by runner
            ),
            agent_config=AgentConfig(
                agent_type="project_extraction",
                provider="google",
                additional_context={
                    "project_id": project_id,
                    "project_name": project_name or "Unnamed Project",
                    "current_fingerprint": fingerprint_str,
                    "conversation_history": conversation_str,
                    "user_message": latest_exchange.get("user", ""),
                    "assistant_response": latest_exchange.get("assistant", "")
                }
            )
        )
        
        logger.info(f"[create_extraction_invocation] Invocation created successfully")
        return invocation
        
    except Exception as e:
        logger.error(f"[create_extraction_invocation] Failed to create invocation: {str(e)}")
        raise


def _format_fingerprint_for_extraction(fingerprint: Optional[ProjectFingerprint]) -> str:
    """
    Format current fingerprint state for extraction context.
    
    Args:
        fingerprint: Current fingerprint data
        
    Returns:
        Formatted string representation optimized for extraction
    """
    if not fingerprint:
        return "No existing fingerprint data."
    
    # Create a clean JSON representation using Pydantic model
    try:
        # Convert Pydantic model to dict, excluding None values
        fingerprint_dict = fingerprint.dict(exclude_none=True)
        return json.dumps(fingerprint_dict, indent=2)
    except Exception as e:
        logger.warning(f"[_format_fingerprint_for_extraction] Failed to format fingerprint: {str(e)}")
        return str(fingerprint)


def validate_field_update(update: FingerprintFieldUpdate) -> bool:
    """
    Validate a field update for quality and confidence.
    
    Args:
        update: The field update to validate
        
    Returns:
        True if the update meets quality standards
    """
    # Very generous minimum confidence threshold - we want to capture insights
    # Aligned with prompt guidance of 0.3+ confidence being acceptable
    if update.confidence is not None and update.confidence < 0.25:
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: confidence too low ({update.confidence})")
        return False
    
    # Basic field name validation
    if not update.field or not isinstance(update.field, str):
        logger.debug(f"[validate_field_update] Rejecting update: invalid field name")
        return False
    
    # More lenient field name validation - allow reasonable inferences
    if not validate_field_name(update.field):
        # Log but don't reject - let's be more generous about field names
        logger.debug(f"[validate_field_update] Field {update.field} not in strict schema, but allowing for conversation flow")
        # Only reject if it's clearly invalid
        if not update.field.replace('_', '').replace('-', '').isalnum():
            logger.debug(f"[validate_field_update] Rejecting update for {update.field}: invalid field format")
            return False
    
    # More lenient value validation - allow short but meaningful values
    if update.value is None:
        logger.debug(f"[validate_field_update] Rejecting update for {update.field}: null value")
        return False
    
    if isinstance(update.value, str):
        # Allow shorter strings but reject truly empty ones
        if len(update.value.strip()) < 2:
            logger.debug(f"[validate_field_update] Rejecting update for {update.field}: value too short")
            return False
    
    return True


def _parse_extraction_response(response_content: str) -> List[FingerprintFieldUpdate]:
    """
    Parse natural text response to extract field updates.
    
    Attempts to find and parse JSON field updates from the response.
    Validates and sanitizes values to prevent [object Object] issues.
    
    Args:
        response_content: Natural text response from the agent
        
    Returns:
        List of parsed field updates
    """
    try:
        logger.debug(f"[_parse_extraction_response] Parsing response: length {len(response_content)} chars")
        
        # Try to find JSON in the response
        import json
        import re
        
        field_updates = []
        
        # Look for JSON blocks in the response
        json_blocks = re.findall(r'```json\s*(.*?)\s*```', response_content, re.DOTALL)
        if not json_blocks:
            # Look for JSON objects without code blocks
            json_blocks = re.findall(r'\{[^}]*"field"[^}]*\}', response_content)
        
        logger.debug(f"[_parse_extraction_response] Found {len(json_blocks)} JSON blocks in response")
        
        for json_block in json_blocks:
            try:
                # Try to parse as a single object
                parsed = json.loads(json_block)
                if isinstance(parsed, dict) and 'field' in parsed:
                    # Validate and sanitize the value before creating update
                    sanitized_value = _sanitize_extraction_value(
                        parsed.get('field'),
                        parsed.get('value')
                    )
                    
                    if sanitized_value is not None:
                        field_update = FingerprintFieldUpdate(
                            field=parsed.get('field'),
                            value=sanitized_value,
                            confidence=parsed.get('confidence', 0.5),
                            reasoning=parsed.get('reasoning', '')
                        )
                        field_updates.append(field_update)
                    else:
                        logger.debug(
                            f"[_parse_extraction_response] Skipping field '{parsed.get('field')}' "
                            f"due to invalid value"
                        )
                        
                elif isinstance(parsed, list):
                    # Handle array of field updates
                    for item in parsed:
                        if isinstance(item, dict) and 'field' in item:
                            sanitized_value = _sanitize_extraction_value(
                                item.get('field'),
                                item.get('value')
                            )
                            
                            if sanitized_value is not None:
                                field_update = FingerprintFieldUpdate(
                                    field=item.get('field'),
                                    value=sanitized_value,
                                    confidence=item.get('confidence', 0.5),
                                    reasoning=item.get('reasoning', '')
                                )
                                field_updates.append(field_update)
            except json.JSONDecodeError as json_err:
                logger.warning(f"[_parse_extraction_response] Failed to parse JSON block: {str(json_err)[:100]}")
                continue
        
        if len(field_updates) == 0:
            # Log the full response for debugging when no extractions found
            logger.warning(
                f"[_parse_extraction_response] ⚠️ ZERO EXTRACTIONS FOUND - Full response:\n"
                f"{'='*80}\n"
                f"{response_content[:1000]}\n"  # First 1000 chars
                f"{'='*80}"
            )
        elif len(field_updates) < 3:
            # Warn if fewer than expected
            logger.warning(
                f"[_parse_extraction_response] ⚠️ Only {len(field_updates)} extractions found "
                f"(expected 4-5 minimum)"
            )
        
        logger.info(f"[_parse_extraction_response] Successfully parsed {len(field_updates)} field updates")
        return field_updates
        
    except Exception as e:
        logger.error(f"[_parse_extraction_response] Failed to parse response: {str(e)}")
        return []


def _sanitize_extraction_value(field_name: str, value: Any) -> Any:
    """
    Sanitize extraction value to prevent [object Object] issues.
    
    CRITICAL: For complex structured fields (change_triggers, key_phases),
    we ACCEPT properly structured objects but REJECT simple strings/arrays.
    
    Args:
        field_name: Name of the field being extracted
        value: The extracted value
        
    Returns:
        Sanitized value or None if invalid
    """
    if value is None:
        return None
    
    # Complex structured fields - must be properly structured arrays/objects
    COMPLEX_ARRAY_FIELDS = {
        "change_triggers": ["condition_type", "threshold", "response_style"],
        "key_phases": ["name", "essence", "estimated_duration", "readiness_indicators"],
        "event_triggers": ["trigger_pattern", "response_personality", "coordination_rules"],
        "dynamic_dimensions": ["dimension_name", "dimension_type", "measurement_approach", "evolution_sensitivity", "ui_representation"]
    }
    
    COMPLEX_OBJECT_FIELDS = {
        "morning_persona": ["energy_match", "focus_style", "preparation_depth"],
        "evening_persona": ["reflection_approach", "consolidation_style", "transition_support"]
    }
    
    # Simple array fields that should be string arrays
    SIMPLE_ARRAY_FIELDS = {
        "working_style", "personal_growth", "tangible_deliverables",
        "intangible_benefits", "motivation_style", "stability_zones",
        "growth_edges", "user_constraints", "external_dependencies",
        "support_systems", "potential_obstacles"
    }
    
    # Validate complex array fields (arrays of structured objects)
    if field_name in COMPLEX_ARRAY_FIELDS:
        required_props = COMPLEX_ARRAY_FIELDS[field_name]
        
        # Must be an array
        if not isinstance(value, list):
            logger.warning(
                f"[_sanitize_extraction_value] ⚠️ REJECTING '{field_name}': "
                f"Must be an array of objects, got {type(value)}"
            )
            return None
        
        # Check each item in the array
        for item in value:
            # Each item must be a dict with required properties
            if not isinstance(item, dict):
                logger.warning(
                    f"[_sanitize_extraction_value] ⚠️ REJECTING '{field_name}': "
                    f"Array items must be objects with properties {required_props}, "
                    f"not simple strings. Got: {type(item)}"
                )
                return None
            
            # Check for required properties
            missing_props = [prop for prop in required_props if prop not in item]
            if missing_props:
                logger.warning(
                    f"[_sanitize_extraction_value] ⚠️ REJECTING '{field_name}': "
                    f"Object missing required properties: {missing_props}. "
                    f"Required: {required_props}"
                )
                return None
        
        # Valid structured array - accept it
        logger.info(f"[_sanitize_extraction_value] ✅ Accepted structured array for '{field_name}'")
        return value
    
    # Validate complex object fields
    if field_name in COMPLEX_OBJECT_FIELDS:
        required_props = COMPLEX_OBJECT_FIELDS[field_name]
        
        # Must be a dict
        if not isinstance(value, dict):
            logger.warning(
                f"[_sanitize_extraction_value] ⚠️ REJECTING '{field_name}': "
                f"Must be an object with properties {required_props}, got {type(value)}"
            )
            return None
        
        # Check for required properties
        missing_props = [prop for prop in required_props if prop not in value]
        if missing_props:
            logger.warning(
                f"[_sanitize_extraction_value] ⚠️ REJECTING '{field_name}': "
                f"Object missing required properties: {missing_props}"
            )
            return None
        
        # Valid structured object - accept it
        logger.info(f"[_sanitize_extraction_value] ✅ Accepted structured object for '{field_name}'")
        return value
    
    # For simple array fields, ensure we have a proper string array
    if field_name in SIMPLE_ARRAY_FIELDS:
        if isinstance(value, list):
            # Ensure all items are strings, not objects
            sanitized = []
            for item in value:
                if isinstance(item, str):
                    sanitized.append(item)
                elif isinstance(item, dict):
                    # REJECT - this should be a string array, not object array
                    logger.warning(
                        f"[_sanitize_extraction_value] ⚠️ Found object in simple array field '{field_name}'. "
                        f"This causes [object Object] issues. Rejecting entire extraction."
                    )
                    return None
                else:
                    # Convert to string
                    sanitized.append(str(item))
            return sanitized if sanitized else None
        elif isinstance(value, str):
            # Single string - convert to array
            return [value]
        else:
            logger.warning(
                f"[_sanitize_extraction_value] Invalid type for array field '{field_name}': {type(value)}"
            )
            return None
    
    # For other fields, accept as-is
    return value


def filter_high_quality_updates(updates: List[FingerprintFieldUpdate]) -> List[FingerprintFieldUpdate]:
    """
    Filter field updates to only include high-quality extractions.
    
    Args:
        updates: Raw field updates from extraction
        
    Returns:
        Filtered list of high-quality updates
    """
    high_quality_updates = []
    
    for update in updates:
        if validate_field_update(update):
            high_quality_updates.append(update)
        else:
            logger.debug(f"[filter_high_quality_updates] Filtered out low-quality update for field: {update.field}")
    
    logger.info(f"[filter_high_quality_updates] Kept {len(high_quality_updates)} out of {len(updates)} updates")
    return high_quality_updates
