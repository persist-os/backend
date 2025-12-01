"""
Artifact Normalizer - Centralized Artifact Normalization Service

Normalizes output_data to BaseArtifactAIGenerated:
- Extract type (try multiple keys: type, artifactType)
- Extract dataModel (try multiple keys: dataModel, data_model, schema, model)
- Extract data (try multiple keys: data, content, items)
- Extract tags and title
- Coerce data type based on artifact_type (structured_list → list, others → dict)
- Validate and auto-fix layout (use ArtifactValidator from Phase 2)

Used by: agent_coordinator, any artifact processing pipeline
"""

import logging
import threading
from typing import Dict, Any, Optional, Type

from app.models.artifacts import BaseArtifactAIGenerated
from app.models.artifact_registry import VALID_ARTIFACT_TYPES
from app.services.artifact_validator import get_artifact_validator

logger = logging.getLogger(__name__)


class ArtifactNormalizer:
    """
    Centralized service for normalizing artifacts.
    
    Handles dict extraction, type coercion, and layout validation
    that was previously in agent_coordinator.py.
    """
    
    def normalize_to_ai_generated(
        self,
        output_data: Any,
        artifact_type: str,
        widget_title: str = ""
    ) -> BaseArtifactAIGenerated:
        """
        Normalize output_data to BaseArtifactAIGenerated.
        
        Handles multiple input formats:
        - Dict with various key names (type, artifactType, dataModel, data_model, etc.)
        - Non-dict types (wrapped as data)
        - Parse errors (wrapped with error metadata)
        
        Args:
            output_data: Raw output data (any format)
            artifact_type: Artifact type identifier
            widget_title: Widget title for context (optional)
            
        Returns:
            BaseArtifactAIGenerated instance
        """
        validator = get_artifact_validator()
        
        try:
            # Already a dict - try to validate, but be lenient
            if isinstance(output_data, dict):
                # Try to extract fields from various possible structures
                normalized_data = {}
                
                # Extract type (try multiple possible keys/locations)
                # CRITICAL: Ensure type is always valid Convex type
                extracted_type = (
                    output_data.get("type") or 
                    output_data.get("artifactType") or 
                    artifact_type or 
                    None
                )
                # Validate extracted type is valid, fallback to artifact_type or "structured_list"
                if extracted_type and extracted_type in VALID_ARTIFACT_TYPES:
                    normalized_data["type"] = extracted_type
                elif artifact_type and artifact_type in VALID_ARTIFACT_TYPES:
                    normalized_data["type"] = artifact_type
                else:
                    normalized_data["type"] = "structured_list"  # Safe default
                
                # Extract dataModel (try multiple possible keys/locations)
                # ✅ FIX: Check if key exists explicitly before falling back (empty dict is valid)
                extracted_data_model = None
                if "dataModel" in output_data:
                    extracted_data_model = output_data.get("dataModel")
                elif "data_model" in output_data:
                    extracted_data_model = output_data.get("data_model")
                elif "schema" in output_data:
                    extracted_data_model = output_data.get("schema")
                elif "model" in output_data:
                    extracted_data_model = output_data.get("model")
                
                # CRITICAL: Ensure dataModel has valid layout (fix invalid layouts before validation)
                if extracted_data_model:
                    normalized_data["dataModel"] = extracted_data_model
                    # Fix invalid layouts immediately
                    if isinstance(extracted_data_model, dict):
                        layout = extracted_data_model.get("layout")
                        if layout:
                            # Validate layout matches artifact type (using centralized service)
                            # CRITICAL: Use artifact_type parameter (from step config) instead of extracted type
                            # Step config is authoritative - LLM output type might be wrong if output is malformed
                            artifact_type_for_layout = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else normalized_data.get("type", "structured_list")
                            allowed_layouts = validator.get_allowed_layouts(artifact_type_for_layout)
                            if layout not in allowed_layouts:
                                # Invalid layout - fix it
                                fixed_layout = validator.get_default_layout(artifact_type_for_layout)
                                logger.warning(
                                    f"[NORMALIZER] Invalid layout '{layout}' for {artifact_type_for_layout}. "
                                    f"Auto-fixing to '{fixed_layout}' before validation"
                                )
                                normalized_data["dataModel"]["layout"] = fixed_layout
                        else:
                            # Missing layout - add default (using centralized service)
                            default_layout = validator.get_default_layout(artifact_type_for_layout)
                            normalized_data["dataModel"]["layout"] = default_layout
                            logger.warning(f"[NORMALIZER] Missing layout in dataModel. Auto-set to '{default_layout}'")
                else:
                    # No dataModel found - use empty dict with default layout (will be fixed by runtime validation below)
                    logger.warning(f"[NORMALIZER] No 'dataModel' key found in output_data. Using empty dict with default layout.")
                    # Set default layout based on artifact type (using centralized service)
                    # CRITICAL: Use artifact_type parameter (from step config) instead of extracted type
                    # Step config is authoritative - LLM output type might be wrong if output is malformed
                    artifact_type_for_default = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else normalized_data.get("type", "structured_list")
                    default_layout = validator.get_default_layout(artifact_type_for_default)
                    normalized_data["dataModel"] = {"layout": default_layout}
                
                # Extract data (try multiple possible keys/locations)
                # ✅ FIX: Don't use entire output_data as fallback - that causes nesting
                # Check if "data" key exists explicitly (even if empty) before falling back
                extracted_data = None
                if "data" in output_data:
                    # Key exists - use it even if empty (empty list/dict is valid)
                    extracted_data = output_data.get("data")
                elif "content" in output_data:
                    extracted_data = output_data.get("content")
                elif "items" in output_data:
                    extracted_data = output_data.get("items")
                
                # ✅ FIX: For structured_list, ensure data is a list (not empty dict)
                if artifact_type == "structured_list":
                    if extracted_data is None:
                        # No data key found - use empty list (correct default)
                        logger.warning(f"[NORMALIZER] No 'data' key found in output_data. Using empty list as default for structured_list.")
                        normalized_data["data"] = []
                    elif isinstance(extracted_data, list):
                        # Already a list - use as-is
                        normalized_data["data"] = extracted_data
                    elif isinstance(extracted_data, dict):
                        # Dict - check if it's empty or contains nested structure
                        if len(extracted_data) == 0:
                            # Empty dict - convert to empty list
                            logger.warning(f"[NORMALIZER] Empty dict for 'data' field. Converting to empty list for structured_list.")
                            normalized_data["data"] = []
                        elif "data" in extracted_data and isinstance(extracted_data.get("data"), list):
                            # Nested structure: {data: [...]}
                            logger.info(f"[NORMALIZER] Found nested 'data' key in extracted_data. Extracting list.")
                            normalized_data["data"] = extracted_data.get("data")
                        elif "items" in extracted_data and isinstance(extracted_data.get("items"), list):
                            # Nested structure: {items: [...]}
                            logger.info(f"[NORMALIZER] Found nested 'items' key in extracted_data. Extracting list.")
                            normalized_data["data"] = extracted_data.get("items")
                        else:
                            # Non-empty dict that doesn't contain a list - might be a single row
                            # But for structured_list, we need a list of rows
                            logger.warning(f"[NORMALIZER] 'data' is a non-empty dict without nested list. Converting to single-item list for structured_list.")
                            normalized_data["data"] = [extracted_data]  # Wrap as single row
                    else:
                        # Other type - convert to list
                        logger.warning(f"[NORMALIZER] 'data' is {type(extracted_data)}. Converting to list for structured_list.")
                        normalized_data["data"] = [{"content": str(extracted_data)}]
                else:
                    # Other artifact types - use extracted_data as-is (or empty dict if None)
                    normalized_data["data"] = extracted_data if extracted_data is not None else {}
                
                # Extract tags
                normalized_data["tags"] = (
                    output_data.get("tags") or
                    output_data.get("tag") or
                    None
                )
                
                # Extract title explicitly (ensure title is preserved during normalization)
                normalized_data["title"] = (
                    output_data.get("title") or
                    output_data.get("artifactTitle") or
                    output_data.get("name") or
                    None
                )
                
                if normalized_data.get("title"):
                    logger.debug(f"[NORMALIZER] Title extracted during normalization: '{normalized_data['title']}'")
                else:
                    logger.warning(f"[NORMALIZER] No title found in output_data during normalization")
                
                # Use model_validate with defaults - will use defaults for missing fields
                ai_artifact = BaseArtifactAIGenerated.model_validate(normalized_data)
            else:
                # Not a dict - wrap it as data
                # CRITICAL: Ensure type is always valid Convex type AND layout is valid
                final_type = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "structured_list"
                
                # CRITICAL: Set valid layout (using centralized service)
                default_layout = validator.get_default_layout(final_type)
                
                ai_artifact = BaseArtifactAIGenerated(
                    type=final_type,
                    data_model={"layout": default_layout},
                    data=output_data,
                    tags=None
                )
        except Exception as parse_error:
            # CRITICAL: Don't fail - wrap raw output and save anyway
            logger.warning(
                f"[NORMALIZER] Failed to parse artifact output (lenient mode): {parse_error}. "
                f"Wrapping raw output and saving anyway."
            )
            logger.debug(f"[NORMALIZER] Raw output_data: {output_data}")
            
            # Wrap whatever we got into a valid structure
            # CRITICAL: Ensure type is always valid Convex type AND layout is valid
            final_type = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "structured_list"
            
            # CRITICAL: Set valid layout for fallback artifact (using centralized service)
            fallback_layout = validator.get_default_layout(final_type)
            
            ai_artifact = BaseArtifactAIGenerated(
                type=final_type,
                data_model={"raw": True, "parse_error": str(parse_error), "layout": fallback_layout},
                data=output_data if isinstance(output_data, (dict, list)) else {"raw_content": str(output_data)},
                tags=None
            )
        
        # Validate and auto-fix layout (CRITICAL: Frontend compatibility)
        # Convert to dict for manipulation
        ai_artifact_dict = ai_artifact.model_dump(by_alias=True) if hasattr(ai_artifact, 'model_dump') else {
            "type": ai_artifact.type,
            "title": ai_artifact.title,
            "dataModel": ai_artifact.data_model,
            "data": ai_artifact.data,
            "tags": ai_artifact.tags
        }
        
        # Validate and auto-fix layout
        ai_artifact_dict = validator.validate_and_fix_layout(ai_artifact_dict, artifact_type)
        
        # Validate and auto-generate title
        ai_artifact_dict = validator.validate_and_generate_title(ai_artifact_dict, artifact_type, widget_title)
        
        # Reconstruct ai_artifact with validated data
        ai_artifact = BaseArtifactAIGenerated.model_validate(ai_artifact_dict)
        
        # PHASE 2: Validate structured_list data using centralized service
        # LENIENT MODE: Validate structured_list artifact but don't block saving
        # Priority is saving to Convex even if structure isn't perfect
        if artifact_type == "structured_list":
            data_model = ai_artifact.data_model
            if not isinstance(data_model, dict):
                logger.warning(f"[NORMALIZER] Invalid dataModel for structured_list: expected dict, got {type(data_model)}. Saving anyway.")
                # Fix it - ensure data_model is a dict
                ai_artifact.data_model = {}
            elif "layout" not in data_model:
                logger.warning(f"[NORMALIZER] Missing 'layout' in dataModel for structured_list. Saving anyway.")
                # Add default layout using validator
                default_layout = validator.get_default_layout(artifact_type)
                ai_artifact.data_model.setdefault("layout", default_layout)
            elif "fields" not in data_model or not isinstance(data_model.get("fields"), list):
                logger.warning(f"[NORMALIZER] Missing or invalid 'fields' array in dataModel for structured_list. Saving anyway.")
                # Add default fields array
                ai_artifact.data_model.setdefault("fields", [])
            elif len(data_model.get("fields", [])) == 0:
                logger.warning(f"[NORMALIZER] Empty 'fields' array in dataModel for structured_list. Saving anyway.")
                # Keep empty - will be fixed later if needed
            
            # Use service to validate structured_list data
            validated_data = validator.validate_structured_list_data(
                data=ai_artifact.data,
                data_model=data_model
            )
            ai_artifact.data = validated_data
        
        # CRITICAL: Final validation - ensure type is always valid Convex type before saving
        if ai_artifact.type not in VALID_ARTIFACT_TYPES:
            logger.warning(
                f"[NORMALIZER] Invalid artifact type '{ai_artifact.type}' detected. "
                f"Fixing to valid type: {artifact_type or 'report'}"
            )
            # Use artifact_type from step config if valid, otherwise use "structured_list"
            ai_artifact.type = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "report"
        
        return ai_artifact


# Singleton instance
_artifact_normalizer: Optional[ArtifactNormalizer] = None
_normalizer_lock = threading.Lock()


def get_artifact_normalizer() -> ArtifactNormalizer:
    """Get singleton artifact normalizer instance (thread-safe)."""
    global _artifact_normalizer
    if _artifact_normalizer is None:
        with _normalizer_lock:
            if _artifact_normalizer is None:
                _artifact_normalizer = ArtifactNormalizer()
    return _artifact_normalizer

