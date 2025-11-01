"""
Data Sanitizer for Project Fingerprint

Handles malformed AI responses and data validation issues by transforming
unexpected formats into valid structured data. Ensures the system never crashes
due to formatting issues while preserving as much information as possible.
"""

from typing import Dict, Any, List, Optional, Union
from agno.utils.log import logger
from app.models.project_discovery_models import (
    ChangeTrigger, 
    KeyPhase, 
    MorningPersona, 
    EveningPersona, 
    EventTrigger,
    DynamicDimension
)


# ============================================================================
# STRUCTURED FIELD DEFINITIONS
# ============================================================================

STRUCTURED_FIELDS = {
    "change_triggers": {"type": "list", "item_model": ChangeTrigger},
    "key_phases": {"type": "list", "item_model": KeyPhase},
    "event_triggers": {"type": "list", "item_model": EventTrigger},
    "dynamic_dimensions": {"type": "list", "item_model": DynamicDimension},
    "morning_persona": {"type": "object", "model": MorningPersona},
    "evening_persona": {"type": "object", "model": EveningPersona},
}

SIMPLE_ARRAY_FIELDS = {
    "working_style", "personal_growth", "tangible_deliverables",
    "intangible_benefits", "motivation_style", "stability_zones",
    "growth_edges", "user_constraints", "external_dependencies",
    "support_systems", "potential_obstacles"
}


# ============================================================================
# CORE SANITIZATION FUNCTIONS
# ============================================================================

def sanitize_fingerprint_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sanitize fingerprint data to handle malformed AI responses.
    
    This function ensures that all data conforms to expected schema formats,
    transforming or repairing malformed data rather than failing validation.
    
    Args:
        data: Raw fingerprint data from Convex or AI extraction
        
    Returns:
        Sanitized data ready for Pydantic validation
    """
    sanitized = data.copy()
    
    for field_name, value in data.items():
        try:
            # Handle structured fields (objects and arrays of objects)
            if field_name in STRUCTURED_FIELDS:
                sanitized[field_name] = _sanitize_structured_field(
                    field_name, 
                    value, 
                    STRUCTURED_FIELDS[field_name]
                )
            
            # Handle simple array fields
            elif field_name in SIMPLE_ARRAY_FIELDS:
                sanitized[field_name] = _sanitize_simple_array(field_name, value)
            
            # Handle numeric fields
            elif field_name in ["complexity_level", "learning_sensitivity"]:
                sanitized[field_name] = _sanitize_numeric_field(field_name, value)
                
        except Exception as e:
            logger.warning(
                f"[sanitize_fingerprint_data] Error sanitizing field '{field_name}': {str(e)}. "
                f"Using default value."
            )
            sanitized[field_name] = _get_default_value(field_name)
    
    return sanitized


def _sanitize_structured_field(
    field_name: str, 
    value: Any, 
    config: Dict[str, Any]
) -> Any:
    """
    Sanitize structured fields (objects or lists of objects).
    
    Handles cases where AI returns strings instead of structured data.
    """
    if value is None:
        return [] if config["type"] == "list" else None
    
    # Handle list fields
    if config["type"] == "list":
        return _sanitize_list_of_objects(field_name, value, config["item_model"])
    
    # Handle object fields
    elif config["type"] == "object":
        return _sanitize_object_field(field_name, value, config["model"])
    
    return value


def _sanitize_list_of_objects(
    field_name: str,
    value: Any,
    model_class: type
) -> List[Any]:
    """
    Sanitize list fields that should contain structured objects.
    
    Converts strings, single objects, or malformed data into proper lists.
    """
    # If it's already a valid list of dicts, try to use it
    if isinstance(value, list):
        sanitized_items = []
        for item in value:
            if isinstance(item, dict):
                try:
                    # Validate against model
                    validated = model_class(**item)
                    sanitized_items.append(item)
                except Exception as e:
                    logger.debug(
                        f"[_sanitize_list_of_objects] Invalid dict in {field_name}: {str(e)}. "
                        f"Converting to text representation."
                    )
                    # Convert invalid dict to text-based version
                    text_item = _dict_to_text_representation(item, model_class)
                    if text_item:
                        sanitized_items.append(text_item)
            elif isinstance(item, str):
                # Convert string to structured object
                converted = _string_to_structured_object(field_name, item, model_class)
                if converted:
                    sanitized_items.append(converted)
            else:
                logger.debug(
                    f"[_sanitize_list_of_objects] Unexpected item type in {field_name}: "
                    f"{type(item)}. Skipping."
                )
        
        return sanitized_items if sanitized_items else []
    
    # If it's a single dict, wrap in list
    elif isinstance(value, dict):
        try:
            model_class(**value)
            return [value]
        except Exception:
            converted = _dict_to_text_representation(value, model_class)
            return [converted] if converted else []
    
    # If it's a string, convert to structured object
    elif isinstance(value, str):
        if not value.strip():
            return []
        
        converted = _string_to_structured_object(field_name, value, model_class)
        return [converted] if converted else []
    
    # Unknown type - log and return empty list
    logger.warning(
        f"[_sanitize_list_of_objects] Unexpected type for {field_name}: "
        f"{type(value)}. Returning empty list."
    )
    return []


def _sanitize_object_field(
    field_name: str,
    value: Any,
    model_class: type
) -> Optional[Dict[str, Any]]:
    """
    Sanitize object fields that should be structured dicts.
    
    Converts strings or malformed data into proper objects.
    """
    if value is None:
        return None
    
    # If it's already a dict, validate and clean
    if isinstance(value, dict):
        try:
            # Try to validate
            model_class(**value)
            return value
        except Exception as e:
            logger.debug(
                f"[_sanitize_object_field] Invalid dict for {field_name}: {str(e)}. "
                f"Attempting to fix."
            )
            return _fix_object_dict(value, model_class)
    
    # If it's a string, try to create a minimal object
    elif isinstance(value, str):
        return _string_to_object(field_name, value, model_class)
    
    # Unknown type
    logger.warning(
        f"[_sanitize_object_field] Unexpected type for {field_name}: "
        f"{type(value)}. Returning None."
    )
    return None


def _sanitize_simple_array(field_name: str, value: Any) -> List[str]:
    """
    Sanitize simple array fields (lists of strings).
    
    Handles cases where AI returns a single string or other formats.
    CRITICAL: Rejects [object Object] values to prevent data corruption.
    """
    if value is None:
        return []
    
    # Already a list
    if isinstance(value, list):
        # Ensure all items are strings and filter out invalid values
        sanitized = []
        for item in value:
            if item is None:
                continue
            
            # Convert to string
            item_str = str(item)
            
            # CRITICAL: Reject [object Object] and similar invalid stringifications
            if '[object' in item_str.lower() or item_str.strip() in ['[object]', 'object']:
                logger.warning(
                    f"[_sanitize_simple_array] ⚠️ Detected [object Object] in {field_name}. "
                    f"Skipping invalid item to prevent data corruption."
                )
                continue
            
            # Reject if it's a dict that was incorrectly stringified
            if isinstance(item, dict):
                logger.warning(
                    f"[_sanitize_simple_array] ⚠️ Found dict object in simple array field '{field_name}'. "
                    f"This should be a string array. Skipping item."
                )
                continue
            
            sanitized.append(item_str)
        
        return sanitized
    
    # Single string - wrap in list
    elif isinstance(value, str):
        if not value.strip():
            return []
        
        # CRITICAL: Reject [object Object] strings
        if '[object' in value.lower() or value.strip() in ['[object]', 'object']:
            logger.warning(
                f"[_sanitize_simple_array] ⚠️ Detected [object Object] in {field_name}. "
                f"Rejecting entire value to prevent data corruption."
            )
            return []
        
        # If it contains commas, split
        if ',' in value:
            return [item.strip() for item in value.split(',') if item.strip()]
        return [value]
    
    # Dict - reject entirely
    elif isinstance(value, dict):
        logger.warning(
            f"[_sanitize_simple_array] ⚠️ Field '{field_name}' should be string array, "
            f"not dict. Rejecting value."
        )
        return []
    
    # Try to convert to string
    item_str = str(value)
    if '[object' in item_str.lower():
        logger.warning(
            f"[_sanitize_simple_array] ⚠️ Value stringifies to [object Object] for {field_name}. "
            f"Rejecting value."
        )
        return []
    
    return [item_str]


def _sanitize_numeric_field(field_name: str, value: Any) -> Optional[float]:
    """
    Sanitize numeric fields, ensuring they're within valid ranges.
    """
    if value is None:
        return None
    
    try:
        num_value = float(value)
        # Clamp to valid range (0-10 for these fields)
        return max(0.0, min(10.0, num_value))
    except (ValueError, TypeError):
        logger.warning(
            f"[_sanitize_numeric_field] Invalid numeric value for {field_name}: {value}. "
            f"Returning None."
        )
        return None


# ============================================================================
# CONVERSION HELPERS
# ============================================================================

def _string_to_structured_object(
    field_name: str,
    text: str,
    model_class: type
) -> Optional[Dict[str, Any]]:
    """
    Convert a text string into a structured object based on field type.
    
    This handles the specific case where AI returns text instead of structured data.
    """
    if not text.strip():
        return None
    
    # Special handling for each model type
    if model_class == ChangeTrigger:
        return _string_to_change_trigger(text)
    elif model_class == KeyPhase:
        return _string_to_key_phase(text)
    elif model_class == EventTrigger:
        return _string_to_event_trigger(text)
    elif model_class == DynamicDimension:
        return _string_to_dynamic_dimension(text)
    
    logger.debug(
        f"[_string_to_structured_object] No converter for model {model_class.__name__}"
    )
    return None


def _string_to_change_trigger(text: str) -> Dict[str, Any]:
    """
    Convert text description to ChangeTrigger object.
    
    Example: "feeling of solid grasp of the topic" becomes a structured trigger.
    """
    return {
        "condition_type": "insight",
        "threshold": 0.7,
        "response_style": text.strip()
    }


def _string_to_key_phase(text: str) -> Dict[str, Any]:
    """Convert text description to KeyPhase object."""
    return {
        "name": text.strip()[:50],  # Use first 50 chars as name
        "essence": text.strip(),
        "estimated_duration": "flexible",
        "readiness_indicators": []
    }


def _string_to_event_trigger(text: str) -> Dict[str, Any]:
    """Convert text description to EventTrigger object."""
    return {
        "trigger_pattern": text.strip(),
        "response_personality": "adaptive",
        "coordination_rules": []
    }


def _string_to_dynamic_dimension(text: str) -> Dict[str, Any]:
    """Convert text description to DynamicDimension object."""
    return {
        "dimension_name": text.strip()[:50],
        "dimension_type": "progress_tracker",
        "measurement_approach": text.strip(),
        "evolution_sensitivity": 5.0,
        "ui_representation": "text"
    }


def _string_to_object(
    field_name: str,
    text: str,
    model_class: type
) -> Optional[Dict[str, Any]]:
    """Convert string to object field (for MorningPersona, EveningPersona)."""
    if model_class == MorningPersona:
        return {
            "energy_match": text.strip(),
            "focus_style": "adaptive",
            "preparation_depth": "balanced"
        }
    elif model_class == EveningPersona:
        return {
            "reflection_approach": text.strip(),
            "consolidation_style": "adaptive",
            "transition_support": "gentle"
        }
    
    return None


def _dict_to_text_representation(
    data: Dict[str, Any],
    model_class: type
) -> Optional[Dict[str, Any]]:
    """
    Convert a malformed dict to a valid representation using text fields.
    
    Attempts to extract useful information from invalid dict structure.
    """
    try:
        # Try to create minimal valid object from available data
        if model_class == ChangeTrigger:
            return {
                "condition_type": str(data.get("condition_type", "insight")),
                "threshold": float(data.get("threshold", 0.5)),
                "response_style": str(data.get("response_style", "adaptive"))
            }
        elif model_class == KeyPhase:
            return {
                "name": str(data.get("name", "Unnamed Phase")),
                "essence": str(data.get("essence", "")),
                "estimated_duration": str(data.get("estimated_duration", "flexible")),
                "readiness_indicators": data.get("readiness_indicators", [])
            }
        # Add more model types as needed
        
    except Exception as e:
        logger.debug(f"[_dict_to_text_representation] Failed to convert dict: {str(e)}")
    
    return None


def _fix_object_dict(
    data: Dict[str, Any],
    model_class: type
) -> Optional[Dict[str, Any]]:
    """
    Attempt to fix a malformed object dict by filling in required fields.
    """
    try:
        # Get required fields from model
        required_fields = model_class.__fields__
        
        fixed = {}
        for field_name, field_info in required_fields.items():
            if field_name in data:
                fixed[field_name] = data[field_name]
            elif field_info.required:
                # Provide sensible default for required field
                fixed[field_name] = _get_field_default(field_name, field_info)
        
        # Validate the fixed dict
        model_class(**fixed)
        return fixed
        
    except Exception as e:
        logger.debug(f"[_fix_object_dict] Could not fix dict: {str(e)}")
        return None


def _get_field_default(field_name: str, field_info: Any) -> Any:
    """Get a sensible default value for a required field."""
    field_type = field_info.annotation
    
    if field_type == str:
        return ""
    elif field_type == float:
        return 0.5
    elif field_type == int:
        return 0
    elif field_type == list or str(field_type).startswith('typing.List'):
        return []
    elif field_type == dict:
        return {}
    
    return None


def _get_default_value(field_name: str) -> Any:
    """Get default value for a field that failed sanitization."""
    if field_name in STRUCTURED_FIELDS:
        config = STRUCTURED_FIELDS[field_name]
        if config["type"] == "list":
            return []
        elif config["type"] == "object":
            return None
    
    if field_name in SIMPLE_ARRAY_FIELDS:
        return []
    
    if field_name in ["complexity_level", "learning_sensitivity"]:
        return None
    
    return None


# ============================================================================
# VALIDATION HELPERS
# ============================================================================

def is_valid_structured_value(field_name: str, value: Any) -> bool:
    """
    Check if a value is valid for a structured field without raising exceptions.
    
    Args:
        field_name: Name of the field
        value: Value to validate
        
    Returns:
        True if valid, False otherwise
    """
    if field_name not in STRUCTURED_FIELDS:
        return True  # Not a structured field, assume valid
    
    config = STRUCTURED_FIELDS[field_name]
    model_class = config.get("item_model") or config.get("model")
    
    if not model_class:
        return True
    
    try:
        if config["type"] == "list":
            if not isinstance(value, list):
                return False
            for item in value:
                if isinstance(item, dict):
                    model_class(**item)
                else:
                    return False
        elif config["type"] == "object":
            if isinstance(value, dict):
                model_class(**value)
            else:
                return False
        return True
    except Exception:
        return False

