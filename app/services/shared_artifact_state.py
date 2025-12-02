"""
Shared Artifact State Service

Convex-backed shared state for team coordination.
All agents see current artifact state. Updates are incremental (merge, don't overwrite).

Pattern: PT:2 (Backend-to-Convex Bridge), L:II (API Integration)
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.convex_toolkit.api.artifacts_convex import get_artifact_by_id, update_artifact
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


class SharedArtifactState:
    """
    Manages shared artifact state for team coordination.
    
    Pattern extracted from Agno Teams:
    - Convex-backed state (all agents see current state)
    - Incremental updates (merge strategy, preserve contributions)
    - No overwrites (agents collaborate, don't replace each other)
    """
    
    def __init__(self, artifact_id: str, user_id: str):
        """
        Initialize shared artifact state.
        
        Args:
            artifact_id: Convex artifact ID
            user_id: User ID (required for Convex queries)
        """
        self.artifact_id = artifact_id
        self.user_id = user_id
    
    async def get_current_state(self) -> Optional[Dict[str, Any]]:
        """
        Get current artifact state from Convex.
        
        Returns:
            Artifact data dict (type, data, data_model, tags, metadata) or None if not found
            
        Pattern: PT:2 (Backend-to-Convex Bridge)
        """
        try:
            logger.info(
                f"[SharedArtifactState] Fetching current state for artifact {self.artifact_id}"
            )
            
            response: ConvexResponse[Dict[str, Any]] = await get_artifact_by_id(
                artifact_id=self.artifact_id,
                user_id=self.user_id
            )
            
            if not response.success or not response.data:
                logger.warning(
                    f"[SharedArtifactState] Artifact {self.artifact_id} not found or access denied"
                )
                return None
            
            artifact = response.data
            
            # Extract relevant state fields
            state = {
                "type": artifact.get("type"),
                "data": artifact.get("data"),
                "data_model": artifact.get("data_model"),
                "tags": artifact.get("tags"),
                "metadata": artifact.get("metadata"),
                "title": artifact.get("title"),
            }
            
            logger.info(
                f"[SharedArtifactState] ✅ Fetched current state for artifact {self.artifact_id}"
            )
            
            return state
            
        except Exception as e:
            logger.error(
                f"[SharedArtifactState] ❌ Failed to get current state: {e}",
                exc_info=True
            )
            return None
    
    async def update_incremental(
        self,
        merged_data: Dict[str, Any],
        updated_by: str,
        edit_source: str = "widget"
    ) -> bool:
        """
        Update artifact state incrementally in Convex.
        
        Note: Merging logic is handled by ArtifactMergeService (Phase 4).
        This method just updates Convex with the merged data.
        
        Args:
            merged_data: Merged artifact data (from ArtifactMergeService)
            updated_by: Widget/user ID making update
            edit_source: Edit source ("widget" or "user")
            
        Returns:
            True if update successful, False otherwise
            
        Pattern: PT:2 (Backend-to-Convex Bridge), L:II (API Integration)
        """
        try:
            logger.info(
                f"[SharedArtifactState] Updating artifact {self.artifact_id} incrementally"
            )
            
            # Extract fields from merged_data
            data = merged_data.get("data")
            data_model = merged_data.get("data_model")
            tags = merged_data.get("tags")
            
            # Get current version for optimistic concurrency control
            current_state = await self.get_current_state()
            expected_version = None
            if current_state and current_state.get("metadata"):
                expected_version = current_state["metadata"].get("version")
            
            # Update artifact in Convex
            response: ConvexResponse[bool] = await update_artifact(
                artifact_id=self.artifact_id,
                data=data,
                data_model=data_model,
                tags=tags,
                updated_by=updated_by,
                edit_source=edit_source,
                expected_version=expected_version
            )
            
            if not response.success:
                # Check for version conflict
                if response.error == "VERSION_CONFLICT":
                    logger.warning(
                        f"[SharedArtifactState] ⚠️ Version conflict for artifact {self.artifact_id}. "
                        f"Expected version {expected_version}, but artifact was updated by another agent."
                    )
                    # Return False - caller should retry with fresh state
                    return False
                
                logger.error(
                    f"[SharedArtifactState] ❌ Failed to update artifact: {response.error}"
                )
                return False
            
            logger.info(
                f"[SharedArtifactState] ✅ Updated artifact {self.artifact_id} incrementally"
            )
            
            return True
            
        except Exception as e:
            logger.error(
                f"[SharedArtifactState] ❌ Failed to update incrementally: {e}",
                exc_info=True
            )
            return False
    
    async def get_data(self) -> Optional[Any]:
        """
        Get current artifact data (convenience method).
        
        Returns:
            Artifact data field or None
        """
        state = await self.get_current_state()
        return state.get("data") if state else None
    
    async def get_data_model(self) -> Optional[Any]:
        """
        Get current artifact data_model (convenience method).
        
        Returns:
            Artifact data_model field or None
        """
        state = await self.get_current_state()
        return state.get("data_model") if state else None


def create_shared_artifact_state(artifact_id: str, user_id: str) -> SharedArtifactState:
    """
    Factory function to create SharedArtifactState instance.
    
    Args:
        artifact_id: Convex artifact ID
        user_id: User ID
        
    Returns:
        SharedArtifactState instance
    """
    return SharedArtifactState(artifact_id=artifact_id, user_id=user_id)

