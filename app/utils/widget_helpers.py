"""
Widget Utility Functions - Reusable widget operations

Centralizes common widget operations to eliminate code duplication.
"""
from typing import Dict, Any, List


def extract_widget_id(widget: Dict[str, Any]) -> str:
    """
    Extract widget ID from Convex widget object (handles both formats).
    
    Convex uses '_id' for database ID, but some legacy code uses 'widget_id' slug.
    This function handles both cases.
    
    Args:
        widget: Widget dictionary from Convex
    
    Returns:
        Widget ID string
    
    Raises:
        ValueError: If widget has neither '_id' nor 'widget_id' field
    """
    widget_id = widget.get("_id") or widget.get("widget_id")
    if not widget_id:
        raise ValueError("Widget missing both '_id' and 'widget_id' fields")
    return widget_id


def extract_output_artifacts(widget: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extract output artifacts from widget config (handles camelCase or snake_case).
    
    Convex uses camelCase (outputArtifacts), Python uses snake_case (output_artifacts).
    This function handles both formats.
    
    Args:
        widget: Widget dictionary from Convex
    
    Returns:
        List of artifact specification dictionaries
    """
    return widget.get("outputArtifacts") or widget.get("output_artifacts", [])


def decode_redis_value(value: Any) -> str:
    """
    Decode Redis byte value to string.
    
    Redis stores values as bytes. This function handles conversion to string,
    with fallback for non-byte values.
    
    Args:
        value: Value from Redis (may be bytes or string)
    
    Returns:
        String value
    """
    if isinstance(value, bytes):
        return value.decode('utf-8')
    return str(value)

