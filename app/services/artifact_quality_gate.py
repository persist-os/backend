"""
Artifact Quality Gate Service

LAW VI: Unified quality gate system that rejects empty/N/A artifacts, prevents duplicates,
ensures version improvement, and tracks quality metrics.

This service extends schema validation with content quality checks:
- Content quality validation (reject empty/N/A artifacts)
- Deduplication (prevent duplicate artifacts)
- Version comparison (ensure improvement)
- Quality-aware merging (preserve good data)
- Quality metrics tracking (measure quality over time)

Used by: artifact_generator, artifact_persistence_service, unified_artifact_service
"""

import logging
import threading
import hashlib
import json
import time
from typing import Dict, Any, Optional, List, Tuple
from pydantic import BaseModel, Field
from app.models.artifact_registry import VALID_ARTIFACT_TYPES

logger = logging.getLogger(__name__)


class QualityResult(BaseModel):
    """
    Quality gate result model.
    
    Standardized response for quality gate validation.
    """
    passed: bool = Field(description="Whether quality gate passed")
    reason: Optional[str] = Field(default=None, description="Reason for pass/fail")
    quality_score: Optional[float] = Field(default=None, description="Quality score (0-100)")
    
    model_config = {"extra": "forbid"}


class ArtifactQualityGate:
    """
    Unified quality gate service for artifact validation.
    
    PHASE 1: Content quality validation (reject empty/N/A artifacts)
    PHASE 2: Deduplication (prevent duplicate artifacts)
    Future phases: Version comparison, quality-aware merging, metrics tracking
    """
    
    def __init__(self):
        """Initialize quality gate service."""
        pass
    
    async def validate_artifact(
        self,
        artifact_data: Any,
        artifact_type: str,
        data_model: Optional[Dict[str, Any]] = None,
        existing_artifact_id: Optional[str] = None,
        project_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> QualityResult:
        """
        Validate artifact quality (content quality, deduplication, version comparison).
        
        Args:
            artifact_data: The artifact's data field (dict or list)
            artifact_type: Artifact type (summary, tracker, timeline, analysis, report, structured_list)
            data_model: The artifact's dataModel field (optional)
            existing_artifact_id: Existing artifact ID for version comparison (optional)
            project_id: Project ID for deduplication scope (optional)
            user_id: User ID for access control (optional, required for deduplication)
        
        Returns:
            QualityResult with passed status and reason
        """
        # PHASE 1: Content quality validation
        content_result = self._validate_content_quality(artifact_data, artifact_type)
        if not content_result.passed:
            return content_result
        
        # PHASE 2: Deduplication check
        if project_id and user_id:
            duplicate_result = await self._check_duplicate(
                artifact_data=artifact_data,
                artifact_type=artifact_type,
                project_id=project_id,
                user_id=user_id
            )
            if not duplicate_result.passed:
                return duplicate_result
        
        # PHASE 3: Version comparison (ensure improvement)
        if existing_artifact_id and user_id:
            version_result = await self._compare_version_quality(
                existing_artifact_id=existing_artifact_id,
                new_data=artifact_data,
                artifact_type=artifact_type,
                user_id=user_id
            )
            if not version_result.passed:
                return version_result
        
        # Future phases will add:
        # - Quality-aware merging
        # - Quality metrics tracking
        
        return QualityResult(passed=True, reason="Quality gate passed")
    
    def _validate_content_quality(
        self,
        artifact_data: Any,
        artifact_type: str
    ) -> QualityResult:
        """
        Validate content quality (reject empty/N/A artifacts).
        
        Checks:
        - Empty data detection
        - N/A value detection
        - Placeholder detection
        - Completeness check
        
        Args:
            artifact_data: The artifact's data field (dict or list)
            artifact_type: Artifact type identifier
        
        Returns:
            QualityResult with passed status and reason
        """
        # Check for empty data
        if self._is_empty(artifact_data):
            return QualityResult(
                passed=False,
                reason="Artifact data is empty"
            )
        
        # Check for all "N/A" values
        if self._is_all_na(artifact_data):
            return QualityResult(
                passed=False,
                reason="Artifact data contains only 'N/A' values"
            )
        
        # Check for placeholder values
        if self._is_placeholder_only(artifact_data):
            return QualityResult(
                passed=False,
                reason="Artifact data contains only placeholders"
            )
        
        # Check completeness (required fields have real values)
        if not self._is_complete(artifact_data, artifact_type):
            return QualityResult(
                passed=False,
                reason="Artifact data is incomplete (missing required fields with real values)"
            )
        
        return QualityResult(passed=True, reason="Content quality validation passed")
    
    def _is_empty(self, data: Any) -> bool:
        """
        Check if data is empty.
        
        Args:
            data: Data to check (any type)
        
        Returns:
            True if data is empty, False otherwise
        """
        if data is None:
            return True
        
        if isinstance(data, (str, bytes)):
            return len(data.strip()) == 0
        
        if isinstance(data, (list, tuple, dict)):
            return len(data) == 0
        
        return False
    
    def _is_all_na(self, data: Any) -> bool:
        """
        Check if all values are "N/A" or similar placeholder values.
        
        Args:
            data: Data to check (any type)
        
        Returns:
            True if all values are "N/A", False otherwise
        """
        na_values = {"n/a", "na", "none", "null", "nil", ""}
        
        if isinstance(data, dict):
            # Check all values in dict
            for value in data.values():
                if not self._is_na_value(value, na_values):
                    return False
            return len(data) > 0  # Empty dict is handled by _is_empty
        
        if isinstance(data, list):
            # Check all items in list
            if len(data) == 0:
                return False  # Empty list is handled by _is_empty
            
            for item in data:
                if isinstance(item, dict):
                    # Check all values in dict item
                    for value in item.values():
                        if not self._is_na_value(value, na_values):
                            return False
                elif not self._is_na_value(item, na_values):
                    return False
            return True
        
        # For primitive values, check if it's N/A
        return self._is_na_value(data, na_values)
    
    def _is_na_value(self, value: Any, na_values: set) -> bool:
        """
        Check if a single value is N/A.
        
        Args:
            value: Value to check
            na_values: Set of N/A strings to match
        
        Returns:
            True if value is N/A, False otherwise
        """
        if value is None:
            return True
        
        if isinstance(value, str):
            return value.strip().lower() in na_values
        
        if isinstance(value, (list, dict)):
            # Recursively check nested structures
            return self._is_all_na(value)
        
        return False
    
    def _is_placeholder_only(self, data: Any) -> bool:
        """
        Check if data contains only placeholder values.
        
        Placeholder patterns:
        - "TBD", "TODO", "Coming soon"
        - Generic patterns like "Item 1", "Item 2"
        - Repeated identical values
        
        Args:
            data: Data to check (any type)
        
        Returns:
            True if data contains only placeholders, False otherwise
        """
        placeholder_patterns = {
            "tbd", "todo", "coming soon", "placeholder", "example",
            "sample", "test", "dummy", "mock", "fake"
        }
        
        if isinstance(data, dict):
            # Check all values in dict
            for value in data.values():
                if not self._is_placeholder_value(value, placeholder_patterns):
                    return False
            return len(data) > 0
        
        if isinstance(data, list):
            if len(data) == 0:
                return False
            
            # Check if all items are placeholders
            for item in data:
                if isinstance(item, dict):
                    for value in item.values():
                        if not self._is_placeholder_value(value, placeholder_patterns):
                            return False
                elif not self._is_placeholder_value(item, placeholder_patterns):
                    return False
            
            # Check for generic patterns (e.g., "Item 1", "Item 2")
            if self._is_generic_pattern(data):
                return True
            
            return True
        
        return self._is_placeholder_value(data, placeholder_patterns)
    
    def _is_placeholder_value(self, value: Any, patterns: set) -> bool:
        """
        Check if a single value is a placeholder.
        
        Args:
            value: Value to check
            patterns: Set of placeholder patterns to match
        
        Returns:
            True if value is a placeholder, False otherwise
        """
        if value is None:
            return True
        
        if isinstance(value, str):
            value_lower = value.strip().lower()
            # Check if value matches placeholder patterns
            if any(pattern in value_lower for pattern in patterns):
                return True
            # Check if value is very short (likely placeholder)
            if len(value_lower) < 3:
                return True
        
        if isinstance(value, (list, dict)):
            return self._is_placeholder_only(value)
        
        return False
    
    def _is_generic_pattern(self, data: List[Any]) -> bool:
        """
        Check if data follows generic patterns (e.g., "Item 1", "Item 2").
        
        Args:
            data: List of items to check
        
        Returns:
            True if data follows generic patterns, False otherwise
        """
        if not isinstance(data, list) or len(data) < 2:
            return False
        
        # Check if all items are dicts with similar structure but generic values
        if all(isinstance(item, dict) for item in data):
            # Check if all items have same keys but generic values
            first_keys = set(data[0].keys())
            for item in data[1:]:
                if set(item.keys()) != first_keys:
                    return False
            
            # Check if values are generic (e.g., "Item 1", "Item 2")
            for key in first_keys:
                values = [item.get(key) for item in data if key in item]
                if all(isinstance(v, str) for v in values):
                    # Check if values follow pattern like "Item 1", "Item 2"
                    if all(v.strip().lower().startswith("item ") for v in values):
                        return True
        
        return False
    
    def _is_complete(self, data: Any, artifact_type: str) -> bool:
        """
        Check if artifact data is complete (required fields have real values).
        
        Args:
            data: Data to check (any type)
            artifact_type: Artifact type identifier
        
        Returns:
            True if data is complete, False otherwise
        """
        if artifact_type not in VALID_ARTIFACT_TYPES:
            # Unknown type - assume complete (let schema validation handle it)
            return True
        
        # Type-specific completeness checks
        if artifact_type == "structured_list":
            # Structured list: data must be list with items that have required fields
            if not isinstance(data, list):
                return False
            if len(data) == 0:
                return False
            # Check if items have at least one non-empty field
            for item in data:
                if isinstance(item, dict):
                    # Check if item has at least one non-empty value
                    has_value = any(
                        v is not None and 
                        (not isinstance(v, str) or v.strip() not in {"", "n/a", "na", "none"})
                        for v in item.values()
                    )
                    if not has_value:
                        return False
                else:
                    # Non-dict item - check if it's not empty
                    if self._is_empty(item):
                        return False
            return True
        
        elif artifact_type in {"summary", "tracker", "timeline", "analysis"}:
            # Dict-based artifacts: check if required fields have real values
            if not isinstance(data, dict):
                return False
            
            # Check if dict has at least one non-empty value
            has_value = any(
                v is not None and 
                (not isinstance(v, str) or v.strip() not in {"", "n/a", "na", "none"})
                for v in data.values()
            )
            return has_value
        
        elif artifact_type == "report":
            # Report: must have markdown or sections with content
            if not isinstance(data, dict):
                return False
            
            if "markdown" in data:
                markdown = data.get("markdown")
                if isinstance(markdown, str) and markdown.strip() not in {"", "n/a", "na"}:
                    return True
            
            if "sections" in data:
                sections = data.get("sections")
                if isinstance(sections, list) and len(sections) > 0:
                    # Check if at least one section has content
                    for section in sections:
                        if isinstance(section, dict):
                            # Check if section has content
                            if any(
                                v is not None and 
                                (not isinstance(v, str) or v.strip() not in {"", "n/a", "na"})
                                for v in section.values()
                            ):
                                return True
                    return False
            
            return False
        
        # Unknown type - assume complete (let schema validation handle it)
        return True
    
    def _generate_fingerprint(
        self,
        artifact_data: Any,
        artifact_type: str
    ) -> str:
        """
        Generate content fingerprint for artifact deduplication.
        
        Creates a hash of artifact data + type for content-based deduplication.
        
        Args:
            artifact_data: The artifact's data field (dict or list)
            artifact_type: Artifact type identifier
        
        Returns:
            Fingerprint string (hex digest)
        """
        # Normalize data for consistent hashing
        # Sort dict keys and list items for deterministic hashing
        normalized_data = self._normalize_for_hashing(artifact_data)
        
        # Create fingerprint: hash of (artifact_type + normalized_data)
        fingerprint_data = {
            "type": artifact_type,
            "data": normalized_data
        }
        
        # Serialize to JSON and hash
        fingerprint_json = json.dumps(fingerprint_data, sort_keys=True, ensure_ascii=False)
        fingerprint_hash = hashlib.sha256(fingerprint_json.encode('utf-8')).hexdigest()
        
        return fingerprint_hash
    
    def _normalize_for_hashing(self, data: Any) -> Any:
        """
        Normalize data for consistent hashing.
        
        Args:
            data: Data to normalize (any type)
        
        Returns:
            Normalized data (dict keys sorted, list items sorted if possible)
        """
        if isinstance(data, dict):
            # Sort dict keys and recursively normalize values
            normalized = {}
            for key in sorted(data.keys()):
                normalized[key] = self._normalize_for_hashing(data[key])
            return normalized
        
        if isinstance(data, list):
            # Normalize each item
            normalized_items = [self._normalize_for_hashing(item) for item in data]
            # Try to sort if all items are comparable
            try:
                # Only sort if items are primitives or dicts with consistent structure
                if all(isinstance(item, (str, int, float, bool)) for item in normalized_items):
                    normalized_items.sort()
                elif all(isinstance(item, dict) for item in normalized_items):
                    # Sort dicts by first key value if available
                    try:
                        normalized_items.sort(key=lambda x: json.dumps(x, sort_keys=True))
                    except (TypeError, ValueError):
                        pass  # Can't sort - keep original order
            except (TypeError, ValueError):
                pass  # Can't sort - keep original order
            return normalized_items
        
        # Primitive types - return as-is
        return data
    
    async def _check_duplicate(
        self,
        artifact_data: Any,
        artifact_type: str,
        project_id: str,
        user_id: str
    ) -> QualityResult:
        """
        Check for duplicate artifacts using content fingerprinting.
        
        Args:
            artifact_data: The artifact's data field (dict or list)
            artifact_type: Artifact type identifier
            project_id: Project ID for deduplication scope
            user_id: User ID for access control
        
        Returns:
            QualityResult with passed status and reason
        """
        try:
            # Generate fingerprint
            fingerprint = self._generate_fingerprint(artifact_data, artifact_type)
            
            # Query for existing artifacts with same fingerprint
            from app.convex_toolkit.api.artifacts_convex import query_artifacts_by_fingerprint
            
            existing_response = await query_artifacts_by_fingerprint(
                fingerprint=fingerprint,
                artifact_type=artifact_type,
                project_id=project_id,
                user_id=user_id
            )
            
            if existing_response.success and existing_response.data:
                existing_artifacts = existing_response.data
                if len(existing_artifacts) > 0:
                    existing_id = existing_artifacts[0].get("_id") or existing_artifacts[0].get("id")
                    return QualityResult(
                        passed=False,
                        reason=f"Duplicate artifact detected (same content as artifact {existing_id})"
                    )
            
            return QualityResult(passed=True, reason="No duplicate artifacts found")
            
        except Exception as e:
            # If deduplication check fails, log warning but don't block artifact creation
            # (graceful degradation - better to allow artifact than block due to query failure)
            logger.warning(f"[QUALITY_GATE] Deduplication check failed: {e}. Allowing artifact creation.")
            return QualityResult(passed=True, reason="Deduplication check skipped due to error")
    
    async def _compare_version_quality(
        self,
        existing_artifact_id: str,
        new_data: Any,
        artifact_type: str,
        user_id: str
    ) -> QualityResult:
        """
        Compare new version quality vs existing version quality.
        
        Ensures new version is better than or equal to existing version.
        Rejects if new version degrades significantly (20% threshold).
        
        Args:
            existing_artifact_id: Existing artifact ID
            new_data: New artifact data
            artifact_type: Artifact type identifier
            user_id: User ID for access control
        
        Returns:
            QualityResult with passed status and reason
        """
        try:
            # Get existing artifact data
            from app.convex_toolkit.api.artifacts_convex import get_artifact_by_id
            
            existing_response = await get_artifact_by_id(
                artifact_id=existing_artifact_id,
                user_id=user_id
            )
            
            if not existing_response.success or not existing_response.data:
                # Can't compare - allow update (graceful degradation)
                logger.warning(f"[QUALITY_GATE] Could not retrieve existing artifact {existing_artifact_id} for comparison. Allowing update.")
                return QualityResult(passed=True, reason="Version comparison skipped (existing artifact not found)")
            
            existing_artifact = existing_response.data
            existing_data = existing_artifact.get("data")
            
            # Calculate quality scores
            existing_score = self._calculate_quality_score(existing_data, artifact_type)
            new_score = self._calculate_quality_score(new_data, artifact_type)
            
            # Compare scores
            if new_score < existing_score:
                # Check for significant degradation (20% threshold)
                degradation_threshold = existing_score * 0.8
                if new_score < degradation_threshold:
                    return QualityResult(
                        passed=False,
                        reason=f"New version quality ({new_score:.1f}) degrades significantly from existing ({existing_score:.1f})",
                        quality_score=new_score
                    )
                else:
                    # Minor degradation (< 20%) - allow but warn
                    logger.warning(
                        f"[QUALITY_GATE] Minor quality degradation detected: "
                        f"existing={existing_score:.1f}, new={new_score:.1f}. Allowing update."
                    )
            
            return QualityResult(
                passed=True,
                reason=f"Version quality maintained or improved (existing={existing_score:.1f}, new={new_score:.1f})",
                quality_score=new_score
            )
            
        except Exception as e:
            # If version comparison fails, log warning but don't block update
            # (graceful degradation - better to allow update than block due to comparison failure)
            logger.warning(f"[QUALITY_GATE] Version comparison failed: {e}. Allowing update.")
            return QualityResult(passed=True, reason="Version comparison skipped due to error")
    
    def _calculate_quality_score(
        self,
        data: Any,
        artifact_type: str
    ) -> float:
        """
        Calculate quality score (0-100) for artifact data.
        
        Quality score = (completeness + usefulness + accuracy) / 3
        
        Args:
            data: Artifact data to score
            artifact_type: Artifact type identifier
        
        Returns:
            Quality score (0.0-100.0)
        """
        completeness = self._calculate_completeness(data, artifact_type)
        usefulness = self._calculate_usefulness(data, artifact_type)
        accuracy = self._calculate_accuracy(data, artifact_type)
        
        # Average of three metrics
        quality_score = (completeness + usefulness + accuracy) / 3.0
        
        return round(quality_score, 1)
    
    def _calculate_completeness(
        self,
        data: Any,
        artifact_type: str
    ) -> float:
        """
        Calculate completeness metric (0-100).
        
        Percentage of required fields with real values (not N/A, not empty).
        
        Args:
            data: Artifact data to evaluate
            artifact_type: Artifact type identifier
        
        Returns:
            Completeness score (0.0-100.0)
        """
        if self._is_empty(data):
            return 0.0
        
        if artifact_type == "structured_list":
            # Structured list: count items with complete fields
            if not isinstance(data, list) or len(data) == 0:
                return 0.0
            
            complete_items = 0
            for item in data:
                if isinstance(item, dict):
                    # Count fields with real values
                    total_fields = len(item)
                    if total_fields == 0:
                        continue
                    
                    real_value_fields = sum(
                        1 for v in item.values()
                        if v is not None and 
                        (not isinstance(v, str) or v.strip().lower() not in {"", "n/a", "na", "none", "null"})
                    )
                    
                    # Item is complete if >50% of fields have real values
                    if real_value_fields / total_fields >= 0.5:
                        complete_items += 1
            
            return (complete_items / len(data)) * 100.0
        
        elif artifact_type in {"summary", "tracker", "timeline", "analysis"}:
            # Dict-based artifacts: count fields with real values
            if not isinstance(data, dict):
                return 0.0
            
            total_fields = len(data)
            if total_fields == 0:
                return 0.0
            
            real_value_fields = sum(
                1 for v in data.values()
                if v is not None and 
                (not isinstance(v, str) or v.strip().lower() not in {"", "n/a", "na", "none", "null"})
            )
            
            return (real_value_fields / total_fields) * 100.0
        
        elif artifact_type == "report":
            # Report: check markdown or sections have content
            if not isinstance(data, dict):
                return 0.0
            
            if "markdown" in data:
                markdown = data.get("markdown")
                if isinstance(markdown, str) and markdown.strip() not in {"", "n/a", "na"}:
                    return 100.0
            
            if "sections" in data:
                sections = data.get("sections")
                if isinstance(sections, list) and len(sections) > 0:
                    # Check if sections have content
                    sections_with_content = sum(
                        1 for section in sections
                        if isinstance(section, dict) and
                        any(
                            v is not None and 
                            (not isinstance(v, str) or v.strip() not in {"", "n/a", "na"})
                            for v in section.values()
                        )
                    )
                    if sections_with_content > 0:
                        return (sections_with_content / len(sections)) * 100.0
            
            return 0.0
        
        # Unknown type - assume complete
        return 100.0
    
    def _calculate_usefulness(
        self,
        data: Any,
        artifact_type: str
    ) -> float:
        """
        Calculate usefulness metric (0-100).
        
        Measures whether data has actual content (not placeholders, not generic patterns).
        
        Args:
            data: Artifact data to evaluate
            artifact_type: Artifact type identifier
        
        Returns:
            Usefulness score (0.0-100.0)
        """
        if self._is_empty(data):
            return 0.0
        
        if self._is_all_na(data):
            return 0.0
        
        if self._is_placeholder_only(data):
            return 0.0
        
        # Check for generic patterns (e.g., "Item 1", "Item 2")
        if isinstance(data, list) and self._is_generic_pattern(data):
            return 20.0  # Low score for generic patterns
        
        # Data has actual content - score based on content richness
        if isinstance(data, dict):
            # Count non-empty, non-placeholder values
            total_values = len(data)
            if total_values == 0:
                return 0.0
            
            useful_values = sum(
                1 for v in data.values()
                if v is not None and
                (not isinstance(v, str) or (
                    len(v.strip()) > 3 and
                    v.strip().lower() not in {"n/a", "na", "none", "null", "tbd", "todo"}
                ))
            )
            
            return (useful_values / total_values) * 100.0
        
        if isinstance(data, list):
            # Count items with useful content
            if len(data) == 0:
                return 0.0
            
            useful_items = 0
            for item in data:
                if isinstance(item, dict):
                    # Check if item has useful content
                    has_useful = any(
                        v is not None and
                        (not isinstance(v, str) or (
                            len(v.strip()) > 3 and
                            v.strip().lower() not in {"n/a", "na", "none", "null", "tbd", "todo"}
                        ))
                        for v in item.values()
                    )
                    if has_useful:
                        useful_items += 1
                elif isinstance(item, str) and len(item.strip()) > 3:
                    useful_items += 1
            
            return (useful_items / len(data)) * 100.0
        
        # Primitive value - check if useful
        if isinstance(data, str):
            if len(data.strip()) > 3 and data.strip().lower() not in {"n/a", "na", "none", "null", "tbd", "todo"}:
                return 100.0
            return 0.0
        
        return 100.0  # Non-string primitives are considered useful
    
    def _calculate_accuracy(
        self,
        data: Any,
        artifact_type: str
    ) -> float:
        """
        Calculate accuracy metric (0-100).
        
        Measures whether data matches expected schema structure.
        (Schema validation is handled separately, this checks basic structure)
        
        Args:
            data: Artifact data to evaluate
            artifact_type: Artifact type identifier
        
        Returns:
            Accuracy score (0.0-100.0)
        """
        # Basic structure validation
        if artifact_type == "structured_list":
            if isinstance(data, list):
                # Check if items are dicts (expected structure)
                if len(data) == 0:
                    return 50.0  # Empty but correct structure
                dict_items = sum(1 for item in data if isinstance(item, dict))
                return (dict_items / len(data)) * 100.0
            return 0.0
        
        elif artifact_type in {"summary", "tracker", "timeline", "analysis", "report"}:
            if isinstance(data, dict):
                return 100.0  # Correct structure
            return 0.0
        
        # Unknown type - assume accurate
        return 100.0
    
    def _merge_with_quality_check(
        self,
        existing_data: Any,
        new_data: Any,
        artifact_type: str,
        data_model: Optional[Dict[str, Any]] = None
    ) -> Any:
        """
        Merge artifacts with quality-aware logic (preserve good fields, replace bad fields).
        
        Field-level quality comparison: preserves better value per field.
        
        Args:
            existing_data: Existing artifact data
            new_data: New artifact data
            artifact_type: Artifact type identifier
            data_model: Artifact dataModel schema (optional, for field extraction)
        
        Returns:
            Merged data with quality-aware field selection
        """
        # If no existing data, return new
        if existing_data is None:
            return new_data
        
        # If no new data, return existing
        if new_data is None:
            return existing_data
        
        # Both are dicts: Field-level quality merge
        if isinstance(existing_data, dict) and isinstance(new_data, dict):
            merged_data = {}
            
            # Get all fields (from both existing and new)
            all_fields = set(existing_data.keys()) | set(new_data.keys())
            
            # Get expected fields from dataModel if available
            expected_fields = self._get_fields(artifact_type, data_model)
            
            for field in all_fields:
                existing_value = existing_data.get(field)
                new_value = new_data.get(field)
                
                # Calculate quality per field
                existing_quality = self._calculate_field_quality(existing_value, artifact_type, field)
                new_quality = self._calculate_field_quality(new_value, artifact_type, field)
                
                # Preserve better value
                if new_quality > existing_quality:
                    merged_data[field] = new_value  # Replace with better
                elif existing_quality > new_quality:
                    merged_data[field] = existing_value  # Preserve existing
                else:
                    # Equal quality - use new value (prefer updates)
                    merged_data[field] = new_value
            
            return merged_data
        
        # Both are lists: Item-level merge (preserve all items, no duplicates)
        if isinstance(existing_data, list) and isinstance(new_data, list):
            merged_list = existing_data.copy()
            for item in new_data:
                if item not in merged_list:
                    merged_list.append(item)
            return merged_list
        
        # Different types or primitives: Use quality comparison
        existing_quality = self._calculate_field_quality(existing_data, artifact_type, None)
        new_quality = self._calculate_field_quality(new_data, artifact_type, None)
        
        if new_quality > existing_quality:
            return new_data
        elif existing_quality > new_quality:
            return existing_data
        else:
            return new_data  # Equal quality - prefer new
    
    def _calculate_field_quality(
        self,
        value: Any,
        artifact_type: str,
        field_name: Optional[str] = None
    ) -> float:
        """
        Calculate quality score for a single field value (0-100).
        
        Args:
            value: Field value to evaluate
            artifact_type: Artifact type identifier
            field_name: Field name (optional, for context)
        
        Returns:
            Field quality score (0.0-100.0)
        """
        if value is None:
            return 0.0
        
        if isinstance(value, str):
            value_stripped = value.strip().lower()
            # Empty or placeholder values
            if value_stripped in {"", "n/a", "na", "none", "null", "nil"}:
                return 0.0
            # Placeholder patterns
            if value_stripped in {"tbd", "todo", "coming soon", "placeholder", "example"}:
                return 10.0
            # Very short values (likely placeholders)
            if len(value_stripped) < 3:
                return 20.0
            # Generic patterns (e.g., "Item 1")
            if value_stripped.startswith("item ") and value_stripped[5:].isdigit():
                return 30.0
            # Real content
            return 100.0
        
        if isinstance(value, (int, float, bool)):
            return 100.0  # Primitives are considered high quality
        
        if isinstance(value, dict):
            # Dict quality = average of field qualities
            if len(value) == 0:
                return 0.0
            field_qualities = [
                self._calculate_field_quality(v, artifact_type, k)
                for k, v in value.items()
            ]
            return sum(field_qualities) / len(field_qualities) if field_qualities else 0.0
        
        if isinstance(value, list):
            # List quality = average of item qualities
            if len(value) == 0:
                return 0.0
            item_qualities = [
                self._calculate_field_quality(item, artifact_type, None)
                for item in value
            ]
            return sum(item_qualities) / len(item_qualities) if item_qualities else 0.0
        
        return 100.0  # Unknown types - assume high quality
    
    def _get_fields(
        self,
        artifact_type: str,
        data_model: Optional[Dict[str, Any]] = None
    ) -> List[str]:
        """
        Get artifact fields from dataModel schema.
        
        Args:
            artifact_type: Artifact type identifier
            data_model: Artifact dataModel schema (optional)
        
        Returns:
            List of field names
        """
        if data_model and isinstance(data_model, dict):
            # Extract fields from dataModel
            if artifact_type == "structured_list":
                # Structured list: fields from dataModel.fields
                fields = data_model.get("fields", [])
                if isinstance(fields, list):
                    return [
                        field.get("key") or field.get("id") or str(i)
                        for i, field in enumerate(fields)
                        if isinstance(field, dict)
                    ]
            elif artifact_type in {"summary", "tracker", "timeline", "analysis"}:
                # Dict-based artifacts: fields from dataModel structure
                # Common patterns: metrics, trackers, eventTypes, insights
                if artifact_type == "summary":
                    metrics = data_model.get("metrics", [])
                    if isinstance(metrics, list):
                        return [
                            m.get("key") or m.get("id") or str(i)
                            for i, m in enumerate(metrics)
                            if isinstance(m, dict)
                        ]
                elif artifact_type == "tracker":
                    trackers = data_model.get("trackers", [])
                    if isinstance(trackers, list):
                        return [
                            t.get("key") or t.get("id") or str(i)
                            for i, t in enumerate(trackers)
                            if isinstance(t, dict)
                        ]
                elif artifact_type == "timeline":
                    event_types = data_model.get("eventTypes", [])
                    if isinstance(event_types, list):
                        return [
                            et.get("key") or et.get("id") or str(i)
                            for i, et in enumerate(event_types)
                            if isinstance(et, dict)
                        ]
                elif artifact_type == "analysis":
                    insights = data_model.get("insights", [])
                    if isinstance(insights, list):
                        return [
                            ins.get("key") or ins.get("id") or str(i)
                            for i, ins in enumerate(insights)
                            if isinstance(ins, dict)
                        ]
            elif artifact_type == "report":
                # Report: sections or markdown
                if "sections" in data_model:
                    return ["sections"]
                elif "markdown" in data_model:
                    return ["markdown"]
        
        # Fallback: return empty list (will use all fields from data)
        return []
    
    async def merge_with_quality(
        self,
        existing_data: Any,
        new_data: Any,
        artifact_type: str,
        data_model: Optional[Dict[str, Any]] = None
    ) -> Any:
        """
        Public method for quality-aware merging (used by unified_artifact_service).
        
        Merges artifacts with quality-aware logic: preserves good fields, replaces bad fields.
        
        Args:
            existing_data: Existing artifact data
            new_data: New artifact data
            artifact_type: Artifact type identifier
            data_model: Artifact dataModel schema (optional)
        
        Returns:
            Merged data with quality-aware field selection
        """
        return self._merge_with_quality_check(
            existing_data=existing_data,
            new_data=new_data,
            artifact_type=artifact_type,
            data_model=data_model
        )
    
    def calculate_quality_metrics(
        self,
        artifact_data: Any,
        artifact_type: str
    ) -> Dict[str, Any]:
        """
        Calculate quality metrics for artifact data (PHASE 5: Metrics Tracking).
        
        Returns quality score, completeness, usefulness, and accuracy metrics.
        
        Args:
            artifact_data: Artifact data to evaluate
            artifact_type: Artifact type identifier
        
        Returns:
            Dict with qualityScore, completeness, usefulness, accuracy, timestamp
        """
        quality_score = self._calculate_quality_score(artifact_data, artifact_type)
        completeness = self._calculate_completeness(artifact_data, artifact_type)
        usefulness = self._calculate_usefulness(artifact_data, artifact_type)
        accuracy = self._calculate_accuracy(artifact_data, artifact_type)
        
        return {
            "qualityScore": quality_score,
            "completeness": completeness,
            "usefulness": usefulness,
            "accuracy": accuracy,
            "timestamp": int(time.time() * 1000)  # Milliseconds
        }


# Singleton instance
_quality_gate: Optional[ArtifactQualityGate] = None
_gate_lock = threading.Lock()


def get_artifact_quality_gate() -> ArtifactQualityGate:
    """Get singleton artifact quality gate instance (thread-safe)."""
    global _quality_gate
    if _quality_gate is None:
        with _gate_lock:
            if _quality_gate is None:
                _quality_gate = ArtifactQualityGate()
    return _quality_gate

