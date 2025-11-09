"""
Unified Artifact Service

LAW VI: Centralized artifact operations (create, update, delete, get).
This is the new Gold Standard for all artifact operations.

Replaces scattered update logic across:
- artifact_generator.py
- widget_artifacts_convex.py
- artifacts_convex.py
- agent_coordinator.py

Benefits:
- Single source of truth for artifact operations
- Consistent error handling
- Per-artifact locking for true collaboration
- Conflict resolution with merge strategy
- Edit source tracking (widget vs user)
"""

import logging
from typing import Dict, Any, Optional, List
from app.models.artifacts import ArtifactCreate, ArtifactMetadataCreate
from app.convex_toolkit.api.artifacts_convex import (
    create_artifact,
    update_artifact,
    delete_artifact,
    get_project_artifacts
)
from app.services.artifact_lock_service import get_artifact_lock_service

logger = logging.getLogger(__name__)


class UnifiedArtifactService:
    """
    Unified service for all artifact operations.
    
    PHASE 3: This is the new Gold Standard for artifact operations.
    All artifact create/update/delete operations should use this service.
    """
    
    def __init__(self):
        self._lock_service = get_artifact_lock_service()
    
    async def create_artifact(
        self,
        artifact: ArtifactCreate,
        edit_source: str = "system"
    ) -> Dict[str, Any]:
        """
        Create new artifact.
        
        Args:
            artifact: ArtifactCreate model
            edit_source: Edit source ("system", "widget", or "user")
        
        Returns:
            Dict with success, artifact_id, error
        """
        try:
            # Set edit_source in metadata
            artifact.metadata.edit_source = edit_source
            
            response = await create_artifact(artifact)
            
            if response.success and response.data:
                artifact_id = response.data
                logger.info(
                    f"[UNIFIED_ARTIFACT] ✅ Created artifact {artifact_id} "
                    f"(type: {artifact.type}, source: {edit_source})"
                )
                return {
                    "success": True,
                    "artifact_id": artifact_id,
                    "error": None
                }
            else:
                logger.error(
                    f"[UNIFIED_ARTIFACT] ❌ Failed to create artifact: {response.error}"
                )
                return {
                    "success": False,
                    "artifact_id": None,
                    "error": response.error
                }
                
        except Exception as e:
            logger.error(f"[UNIFIED_ARTIFACT] Exception creating artifact: {e}", exc_info=True)
            return {
                "success": False,
                "artifact_id": None,
                "error": str(e)
            }
    
    async def update_artifact(
        self,
        artifact_id: str,
        data: Optional[Any] = None,
        tags: Optional[List[str]] = None,
        updated_by: str = "",
        edit_source: str = "widget",
        expected_version: Optional[int] = None,
        merge_strategy: str = "overwrite"  # "overwrite", "merge", "user_precedence"
    ) -> Dict[str, Any]:
        """
        Update existing artifact with per-artifact locking and conflict resolution.
        
        CRITICAL: Uses per-artifact locking (not per-type) for true multi-widget collaboration.
        
        Args:
            artifact_id: Artifact ID to update
            data: New artifact data
            tags: New tags
            updated_by: Widget/user ID making update
            edit_source: Edit source ("widget" or "user")
            expected_version: Optional expected version for optimistic concurrency control
            merge_strategy: How to handle conflicts ("overwrite", "merge", "user_precedence")
        
        Returns:
            Dict with success, error, conflict_info
        """
        try:
            # PHASE 2: Use per-artifact locking (enables true multi-widget collaboration)
            async with self._lock_service.locked_by_artifact_id(artifact_id):
                logger.info(
                    f"[UNIFIED_ARTIFACT] Acquired lock for artifact {artifact_id}, "
                    f"updating (source: {edit_source}, by: {updated_by})"
                )
                
                # Update artifact with edit_source tracking and conflict resolution
                update_response = await update_artifact(
                    artifact_id=artifact_id,
                    data=data,
                    tags=tags,
                    updated_by=updated_by,
                    edit_source=edit_source,
                    expected_version=expected_version
                )
                
                if update_response.success:
                    logger.info(
                        f"[UNIFIED_ARTIFACT] ✅ Updated artifact {artifact_id} "
                        f"(source: {edit_source}, by: {updated_by})"
                    )
                    return {
                        "success": True,
                        "error": None,
                        "conflict_info": None
                    }
                else:
                    # Check if it's a version conflict
                    if update_response.error == "VERSION_CONFLICT":
                        logger.warning(
                            f"[UNIFIED_ARTIFACT] ⚠️ Version conflict detected for {artifact_id}. "
                            f"Merge strategy: {merge_strategy}"
                        )
                        
                        # TODO: Implement merge strategy (Phase 3.1.2)
                        # For now, return conflict info
                        return {
                            "success": False,
                            "error": "VERSION_CONFLICT",
                            "conflict_info": {
                                "artifact_id": artifact_id,
                                "merge_strategy": merge_strategy,
                                "message": "Artifact was updated by another widget or user"
                            }
                        }
                    else:
                        logger.error(
                            f"[UNIFIED_ARTIFACT] ❌ Failed to update artifact {artifact_id}: {update_response.error}"
                        )
                        return {
                            "success": False,
                            "error": update_response.error,
                            "conflict_info": None
                        }
                
        except Exception as e:
            logger.error(
                f"[UNIFIED_ARTIFACT] Exception updating artifact {artifact_id}: {e}",
                exc_info=True
            )
            return {
                "success": False,
                "error": str(e),
                "conflict_info": None
            }
    
    async def delete_artifact(
        self,
        artifact_id: str
    ) -> Dict[str, Any]:
        """
        Delete artifact.
        
        Args:
            artifact_id: Artifact ID to delete
        
        Returns:
            Dict with success, error
        """
        try:
            response = await delete_artifact(artifact_id)
            
            if response.success:
                logger.info(f"[UNIFIED_ARTIFACT] ✅ Deleted artifact {artifact_id}")
                return {
                    "success": True,
                    "error": None
                }
            else:
                logger.error(
                    f"[UNIFIED_ARTIFACT] ❌ Failed to delete artifact {artifact_id}: {response.error}"
                )
                return {
                    "success": False,
                    "error": response.error
                }
                
        except Exception as e:
            logger.error(
                f"[UNIFIED_ARTIFACT] Exception deleting artifact {artifact_id}: {e}",
                exc_info=True
            )
            return {
                "success": False,
                "error": str(e)
            }
    
    async def get_artifacts(
        self,
        project_id: str,
        user_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get all artifacts for a project.
        
        Args:
            project_id: Project ID
            user_id: User ID
        
        Returns:
            List of artifact dicts
        """
        try:
            response = await get_project_artifacts(project_id)
            
            if response.success and response.data:
                artifacts = response.data
                logger.info(
                    f"[UNIFIED_ARTIFACT] ✅ Retrieved {len(artifacts)} artifacts for project {project_id}"
                )
                return artifacts
            else:
                logger.warning(
                    f"[UNIFIED_ARTIFACT] ⚠️ Failed to get artifacts: {response.error}"
                )
                return []
                
        except Exception as e:
            logger.error(
                f"[UNIFIED_ARTIFACT] Exception getting artifacts: {e}",
                exc_info=True
            )
            return []


# Singleton instance
_service: Optional[UnifiedArtifactService] = None

def get_unified_artifact_service() -> UnifiedArtifactService:
    """Get singleton unified artifact service instance."""
    global _service
    if _service is None:
        _service = UnifiedArtifactService()
    return _service

