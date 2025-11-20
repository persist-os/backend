"""
Artifact Validator - Centralized Artifact Validation Service

Validates and auto-fixes artifacts:
- Layout validation (ensure layout matches artifact type)
- Title generation (generate fallback titles for missing titles)
- Structured list data validation (ensure data is list, extract nested structures)

Used by: agent_coordinator, any artifact processing pipeline
"""

import logging
import threading
from typing import Dict, Any, List, Optional

from app.models.artifacts import ARTIFACT_LAYOUTS
from app.models.artifact_registry import VALID_ARTIFACT_TYPES

logger = logging.getLogger(__name__)


class ArtifactValidator:
    """
    Centralized service for validating artifacts.
    
    Handles layout validation, title generation, and structured list data validation
    that was previously scattered across agent_coordinator.py.
    """
    
    def get_allowed_layouts(self, artifact_type: str) -> List[str]:
        """Get allowed layouts for an artifact type (from centralized ARTIFACT_LAYOUTS)."""
        return ARTIFACT_LAYOUTS.get(artifact_type, ["table"])
    
    def get_default_layout(self, artifact_type: str) -> str:
        """Get default layout for an artifact type (first allowed layout)."""
        allowed = self.get_allowed_layouts(artifact_type)
        return allowed[0] if allowed else "table"
    
    def get_type_label(self, artifact_type: str, widget_title: str = "") -> str:
        """Get human-readable label for artifact type (for fallback titles)."""
        type_labels = {
            "structured_list": f"{widget_title} List" if widget_title else "Structured List",
            "report": f"{widget_title} Report" if widget_title else "Report",
            "analysis": f"{widget_title} Analysis" if widget_title else "Analysis",
            "summary": f"{widget_title} Summary" if widget_title else "Summary",
            "tracker": f"{widget_title} Tracker" if widget_title else "Tracker",
            "timeline": f"{widget_title} Timeline" if widget_title else "Timeline",
            "email": f"{widget_title} Email" if widget_title else "Email"
        }
        return type_labels.get(artifact_type, f"{widget_title} Artifact" if widget_title else "Artifact")
    
    def validate_and_fix_layout(
        self,
        artifact_dict: Dict[str, Any],
        artifact_type: str
    ) -> Dict[str, Any]:
        """
        Validate and auto-fix layout.
        
        Checks if layout matches artifact type, auto-fixes invalid layouts,
        adds default layout if missing.
        
        Args:
            artifact_dict: Artifact dict to validate
            artifact_type: Artifact type identifier
            
        Returns:
            Validated artifact dict with fixed layout
        """
        if not artifact_type or artifact_type not in VALID_ARTIFACT_TYPES:
            logger.warning(f"[VALIDATOR] Invalid artifact type '{artifact_type}', skipping layout validation")
            return artifact_dict
        
        # Ensure dataModel exists
        if "dataModel" not in artifact_dict:
            artifact_dict["dataModel"] = {}
        
        layout = artifact_dict.get("dataModel", {}).get("layout")
        
        # Validate layout using centralized helper
        allowed = self.get_allowed_layouts(artifact_type)
        
        if not layout:
            # Missing layout - use default
            default_layout = self.get_default_layout(artifact_type)
            artifact_dict["dataModel"]["layout"] = default_layout
            logger.warning(
                f"[VALIDATOR] Missing layout for {artifact_type}. "
                f"Auto-set to default: '{default_layout}'"
            )
        elif layout not in allowed:
            # Invalid layout - auto-fix to first allowed
            fixed_layout = self.get_default_layout(artifact_type)
            logger.warning(
                f"[VALIDATOR] Invalid layout '{layout}' for {artifact_type}. "
                f"Expected one of: {allowed}. Auto-fixing to '{fixed_layout}'"
            )
            artifact_dict["dataModel"]["layout"] = fixed_layout
            logger.info(f"[VALIDATOR] ✅ Fixed layout to '{fixed_layout}'")
        else:
            logger.debug(f"[VALIDATOR] ✅ Valid layout '{layout}' for {artifact_type}")
        
        return artifact_dict
    
    def validate_and_generate_title(
        self,
        artifact_dict: Dict[str, Any],
        artifact_type: str,
        widget_title: str = ""
    ) -> Dict[str, Any]:
        """
        Validate and auto-generate title.
        
        Checks if title exists and is non-empty, generates fallback title if missing,
        validates title length.
        
        Args:
            artifact_dict: Artifact dict to validate
            artifact_type: Artifact type identifier
            widget_title: Widget title for context (optional)
            
        Returns:
            Validated artifact dict with generated title if needed
        """
        artifact_title = artifact_dict.get("title")
        logger.debug(f"[VALIDATOR] Title extracted: '{artifact_title}' (type: {type(artifact_title).__name__})")
        
        if not artifact_title or not str(artifact_title).strip():
            # Generate descriptive fallback title (using centralized helper)
            artifact_title = self.get_type_label(artifact_type, widget_title)
            artifact_dict["title"] = artifact_title
            logger.warning(
                f"[VALIDATOR] Missing title for {artifact_type}. "
                f"Auto-generated: '{artifact_title}'"
            )
        else:
            # Validate title length (3-10 words recommended)
            title_words = str(artifact_title).strip().split()
            logger.debug(f"[VALIDATOR] Title before validation: '{artifact_title}' ({len(title_words)} words)")
            if len(title_words) < 2:
                logger.warning(
                    f"[VALIDATOR] Title too short: '{artifact_title}'. "
                    f"Consider generating more descriptive title."
                )
            elif len(title_words) > 15:
                logger.warning(
                    f"[VALIDATOR] Title too long: '{artifact_title}'. "
                    f"Consider shortening to 3-10 words."
                )
            logger.debug(f"[VALIDATOR] ✅ Valid title: '{artifact_title}'")
        
        return artifact_dict
    
    def validate_structured_list_data(
        self,
        data: Any,
        data_model: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Validate structured list data.
        
        Ensures data is list, extracts nested structures, validates data rows.
        
        Args:
            data: Data to validate (any type)
            data_model: Data model schema (optional, for field validation)
            
        Returns:
            Validated list of dicts
        """
        # LENIENT: Ensure data is a list, but don't fail if it's not
        if not isinstance(data, list):
            logger.warning(f"[VALIDATOR] Invalid data for structured_list: expected list, got {type(data)}. Converting to list.")
            # ✅ FIX: Don't wrap dict in list - extract actual data content
            # If data is a dict, it might contain the actual list under a key
            if isinstance(data, dict):
                # Check if dict contains actual data array under common keys
                if "data" in data and isinstance(data.get("data"), list):
                    # Nested structure: {data: [...]}
                    logger.info(f"[VALIDATOR] Found nested 'data' key in data. Extracting list.")
                    data = data.get("data")
                elif "items" in data and isinstance(data.get("items"), list):
                    # Nested structure: {items: [...]}
                    logger.info(f"[VALIDATOR] Found nested 'items' key in data. Extracting list.")
                    data = data.get("items")
                elif "content" in data and isinstance(data.get("content"), list):
                    # Nested structure: {content: [...]}
                    logger.info(f"[VALIDATOR] Found nested 'content' key in data. Extracting list.")
                    data = data.get("content")
                else:
                    # Dict doesn't contain a list - check if it looks like a data row
                    # If it has keys that match expected fields, treat it as a single row
                    # Otherwise, log error and use empty list
                    logger.error(f"[VALIDATOR] ❌ Data is dict but doesn't contain list. Dict keys: {list(data.keys())}. Using empty list.")
                    data = []  # Use empty list instead of wrapping
            else:
                # Not a dict or list - convert to empty list (safer than wrapping)
                logger.warning(f"[VALIDATOR] Data is {type(data)}, converting to empty list")
                data = []
        
        # Get expected field keys from schema (if available)
        field_keys = set()
        if data_model and isinstance(data_model, dict) and isinstance(data_model.get("fields"), list):
            field_keys = {field.get("key") for field in data_model.get("fields", []) if isinstance(field, dict) and "key" in field}
        
        # LENIENT: Warn about nested structures but don't fail
        if isinstance(data, list):
            for idx, row in enumerate(data):
                if not isinstance(row, dict):
                    logger.warning(f"[VALIDATOR] Invalid data row {idx} for structured_list: expected dict, got {type(row)}. Skipping validation.")
                    continue
                
                # Check for nested structures (warn only)
                for key, value in row.items():
                    if isinstance(value, (list, dict)):
                        # Allow empty lists/dicts and simple arrays of primitives (for badge/select options)
                        if isinstance(value, list) and len(value) > 0 and not all(isinstance(item, (str, int, float, bool)) for item in value):
                            logger.warning(f"[VALIDATOR] Nested structure detected in data[{idx}].{key}: {type(value)}. Saving anyway.")
                        elif isinstance(value, dict) and len(value) > 0:
                            logger.warning(f"[VALIDATOR] Nested object detected in data[{idx}].{key}. Saving anyway.")
                
                # Warn if row has unexpected keys (but don't fail - might be extra fields)
                if field_keys:
                    unexpected_keys = set(row.keys()) - field_keys
                    if unexpected_keys:
                        logger.warning(f"[VALIDATOR] data[{idx}] has unexpected keys: {unexpected_keys}. Expected: {field_keys}")
        
        # Ensure return value is always a list
        if not isinstance(data, list):
            logger.warning(f"[VALIDATOR] Data is not a list after validation, converting to empty list")
            return []
        
        return data


# Singleton instance
_artifact_validator: Optional[ArtifactValidator] = None
_validator_lock = threading.Lock()


def get_artifact_validator() -> ArtifactValidator:
    """Get singleton artifact validator instance (thread-safe)."""
    global _artifact_validator
    if _artifact_validator is None:
        with _validator_lock:
            if _artifact_validator is None:
                _artifact_validator = ArtifactValidator()
    return _artifact_validator

