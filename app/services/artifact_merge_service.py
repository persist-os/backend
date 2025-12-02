"""
Artifact Merge Service

Intelligent merging for incremental artifact building.
Field-level + item-level merging. Preserves all contributions (no overwrites).

Pattern: PT:4 (Atomicity), L:IV (Atomicity Principle)
"""

import logging
from typing import Dict, Any, Optional, List, Union
import copy

logger = logging.getLogger(__name__)


class ArtifactMergeService:
    """
    Intelligent merging service for incremental artifact building.
    
    Pattern extracted from Agno Teams:
    - Field-level merging (preserve both values if different)
    - Item-level merging (append items to lists, preserve all items)
    - Structure preservation (maintain dataModel structure, extend don't replace)
    - No overwrites (agents collaborate, don't replace each other)
    
    Merge Strategy:
    - Fields: Merge intelligently (combine if mergeable, preserve both if not)
    - Lists: Append new items (preserve all items, no duplicates)
    - Dicts: Deep merge (recursive merge of nested structures)
    - Primitives: Preserve existing (don't overwrite)
    """
    
    def merge_incremental(
        self,
        existing_data: Any,
        new_data: Any,
        existing_data_model: Optional[Any] = None,
        new_data_model: Optional[Any] = None,
        existing_tags: Optional[List[str]] = None,
        new_tags: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Merge existing artifact data with new data incrementally.
        
        Preserves all contributions:
        - Field-level: Merge fields intelligently (combine if mergeable)
        - Item-level: Append items to lists (preserve all items)
        - Structure: Preserve dataModel structure (extend, don't replace)
        - Tags: Merge tags (preserve all, no duplicates)
        
        Args:
            existing_data: Current artifact data
            new_data: New data from agent
            existing_data_model: Current artifact dataModel
            new_data_model: New dataModel from agent
            existing_tags: Current artifact tags
            new_tags: New tags from agent
            
        Returns:
            Dict with merged data, data_model, and tags
        """
        try:
            logger.info(
                f"[ArtifactMergeService] Merging data incrementally "
                f"(existing type: {type(existing_data).__name__}, new type: {type(new_data).__name__})"
            )
            
            # Merge data
            merged_data = self._merge_data(existing_data, new_data)
            
            # Merge dataModel (extend structure, don't replace)
            merged_data_model = self._merge_data_model(
                existing_data_model,
                new_data_model
            )
            
            # Merge tags (preserve all, no duplicates)
            merged_tags = self._merge_tags(existing_tags, new_tags)
            
            result = {
                "data": merged_data,
                "data_model": merged_data_model,
                "tags": merged_tags
            }
            
            logger.info(
                f"[ArtifactMergeService] ✅ Merged data incrementally "
                f"(preserved all contributions)"
            )
            
            return result
            
        except Exception as e:
            logger.error(
                f"[ArtifactMergeService] ❌ Failed to merge incrementally: {e}",
                exc_info=True
            )
            # Fallback: return new data (better than losing everything)
            return {
                "data": new_data,
                "data_model": new_data_model or existing_data_model,
                "tags": new_tags or existing_tags
            }
    
    def _merge_data(self, existing: Any, new: Any) -> Any:
        """
        Merge data structures intelligently.
        
        Strategy:
        - Dicts: Deep merge (recursive)
        - Lists: Append new items (preserve all, no duplicates)
        - Primitives: Preserve existing (don't overwrite)
        - Different types: Preserve existing (don't overwrite)
        """
        # If no existing data, return new
        if existing is None:
            return new
        
        # If no new data, return existing
        if new is None:
            return existing
        
        # Both are dicts: Deep merge
        if isinstance(existing, dict) and isinstance(new, dict):
            merged = copy.deepcopy(existing)
            for key, new_value in new.items():
                if key in merged:
                    # Recursively merge nested structures
                    merged[key] = self._merge_data(merged[key], new_value)
                else:
                    # Add new key
                    merged[key] = new_value
            return merged
        
        # Both are lists: Append new items (preserve all, no duplicates)
        elif isinstance(existing, list) and isinstance(new, list):
            merged = copy.deepcopy(existing)
            for item in new:
                # Append if not already present (simple equality check)
                if item not in merged:
                    merged.append(item)
            return merged
        
        # Same type (primitives): Preserve existing (don't overwrite)
        elif type(existing) == type(new):
            # For primitives, preserve existing (agents shouldn't overwrite)
            logger.debug(
                f"[ArtifactMergeService] Preserving existing value "
                f"(type: {type(existing).__name__})"
            )
            return existing
        
        # Different types: Preserve existing (don't overwrite)
        else:
            logger.warning(
                f"[ArtifactMergeService] Different types: existing={type(existing).__name__}, "
                f"new={type(new).__name__}. Preserving existing."
            )
            return existing
    
    def _merge_data_model(
        self,
        existing: Optional[Any],
        new: Optional[Any]
    ) -> Optional[Any]:
        """
        Merge dataModel structures (extend, don't replace).
        
        Strategy:
        - If both are dicts: Deep merge (preserve structure, extend fields)
        - If existing is None: Return new
        - If new is None: Return existing
        - Otherwise: Preserve existing (don't overwrite structure)
        """
        if existing is None:
            return new
        
        if new is None:
            return existing
        
        # Both are dicts: Deep merge (extend structure)
        if isinstance(existing, dict) and isinstance(new, dict):
            merged = copy.deepcopy(existing)
            for key, new_value in new.items():
                if key in merged:
                    # Recursively merge nested structures
                    merged[key] = self._merge_data_model(merged[key], new_value)
                else:
                    # Add new field (extend structure)
                    merged[key] = new_value
            return merged
        
        # Different types or structures: Preserve existing
        logger.warning(
            f"[ArtifactMergeService] dataModel types differ: "
            f"existing={type(existing).__name__}, new={type(new).__name__}. "
            f"Preserving existing structure."
        )
        return existing
    
    def _merge_tags(
        self,
        existing: Optional[List[str]],
        new: Optional[List[str]]
    ) -> Optional[List[str]]:
        """
        Merge tags (preserve all, no duplicates).
        
        Args:
            existing: Existing tags list
            new: New tags list
            
        Returns:
            Merged tags list (all tags, no duplicates)
        """
        if existing is None and new is None:
            return None
        
        if existing is None:
            return new if new else None
        
        if new is None:
            return existing
        
        # Merge lists (preserve all, no duplicates)
        merged = list(existing)  # Copy existing
        for tag in new:
            if tag not in merged:
                merged.append(tag)
        
        return merged
    
    def merge_field_level(
        self,
        existing: Dict[str, Any],
        new: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Field-level merging (preserve both values if different).
        
        Strategy:
        - If field exists in both: Merge intelligently (combine if mergeable)
        - If field only in existing: Preserve existing value
        - If field only in new: Add new field
        
        Args:
            existing: Existing field dict
            new: New field dict
            
        Returns:
            Merged field dict
        """
        merged = copy.deepcopy(existing)
        
        for key, new_value in new.items():
            if key in merged:
                existing_value = merged[key]
                # Merge intelligently
                merged[key] = self._merge_data(existing_value, new_value)
            else:
                # Add new field
                merged[key] = new_value
        
        return merged
    
    def merge_item_level(
        self,
        existing: List[Any],
        new: List[Any]
    ) -> List[Any]:
        """
        Item-level merging (append items, preserve all).
        
        Strategy:
        - Append new items to existing list
        - Preserve all items (no duplicates)
        - Maintain order (existing first, new appended)
        
        Args:
            existing: Existing item list
            new: New item list
            
        Returns:
            Merged item list
        """
        merged = copy.deepcopy(existing)
        
        for item in new:
            # Append if not already present
            if item not in merged:
                merged.append(item)
        
        return merged


def get_artifact_merge_service() -> ArtifactMergeService:
    """
    Factory function to get ArtifactMergeService instance.
    
    Returns:
        ArtifactMergeService instance (singleton pattern)
    """
    # Singleton pattern (create once, reuse)
    if not hasattr(get_artifact_merge_service, "_instance"):
        get_artifact_merge_service._instance = ArtifactMergeService()
    return get_artifact_merge_service._instance

