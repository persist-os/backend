"""
Artifact Persistence Service - Centralized Artifact Create/Update Service

Handles artifact persistence:
- Resolve artifact ID (assigned_id → name-based → type-based fallback)
- Persist artifact (convert to BaseArtifactCreate, validate, create/update)

Used by: agent_coordinator, any artifact processing pipeline
"""

import logging
import threading
from typing import Dict, Any, List, Optional

from app.models.artifacts import BaseArtifactAIGenerated, BaseArtifactCreate
from app.models.agent_coordination import AgentExecutionStep
from app.services.artifact_validator import get_artifact_validator
from app.convex_toolkit.api.artifacts_convex import (
    create_artifact,
    update_artifact
)

logger = logging.getLogger(__name__)


class ArtifactPersistenceService:
    """
    Centralized service for artifact persistence.
    
    Handles artifact ID resolution and persistence logic
    that was previously in agent_coordinator.py.
    """
    
    def resolve_artifact_id(
        self,
        assigned_id: Optional[str],
        step: AgentExecutionStep,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        artifact_type: str
    ) -> Optional[str]:
        """
        Resolve artifact ID using 3-layer fallback chain.
        
        Args:
            assigned_id: Artifact ID assigned during planning (if any)
            step: Agent execution step
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            artifact_type: Artifact type identifier
            
        Returns:
            Resolved artifact ID or None if not found
        """
        # Layer 1: Use assigned artifact ID from plan FIRST (planning phase assigned it)
        existing_artifact_id = assigned_id
        
        if not existing_artifact_id:
            # Layer 2: Try name-based resolution if agent has artifact name (NEW: programmatic guardrail)
            agent_roster = widget_config.get("agentRoster", [])
            agent_config = next(
                (a for a in agent_roster if a.get("agentId") == step.agent_id),
                None
            )
            if agent_config:
                artifact_name = agent_config.get("artifactName") or agent_config.get("artifactTitle")
                if artifact_name:
                    # Use planner's resolution method programmatically
                    from app.services.agent_execution_planner import get_agent_execution_planner
                    planner = get_agent_execution_planner()
                    existing_artifact_id = planner._resolve_artifact_name_to_id(
                        existing_artifacts=existing_artifacts,
                        artifact_name=artifact_name,
                        artifact_type=artifact_type
                    )
                    if existing_artifact_id:
                        logger.info(
                            f"[PERSISTENCE] ✅ Resolved artifact '{artifact_name}' "
                            f"to ID {existing_artifact_id} via name-based fallback"
                        )
            
            # Layer 3: Type-based search if name resolution failed
            if not existing_artifact_id:
                # 🔴 CRITICAL FIX (TASK 0.1): existing_artifacts should already be validated at entry point
                # But add defensive check here too (should never trigger if entry point validation works)
                if existing_artifacts and not isinstance(existing_artifacts, list):
                    logger.error(
                        f"[PERSISTENCE] CRITICAL: existing_artifacts is STILL not a list at fallback check, "
                        f"got {type(existing_artifacts).__name__}. This should have been caught at entry point!"
                    )
                    # This should never happen if entry point validation works, but handle it defensively
                    existing_artifacts = []
                # Validate all items are dicts
                elif existing_artifacts and not all(isinstance(a, dict) for a in existing_artifacts):
                    logger.warning(
                        f"[PERSISTENCE] existing_artifacts contains non-dict items. "
                        f"Types: {[type(a).__name__ for a in existing_artifacts[:5]]}. Filtering..."
                    )
                    # Filter to only dicts for safety
                    existing_artifacts = [a for a in existing_artifacts if isinstance(a, dict)]
                
                # Search for matching artifact (fallback if not assigned during planning)
                for artifact in existing_artifacts:
                    # Artifacts use 'type' field (not 'artifactType') per Convex schema
                    artifact_type_field = artifact.get("type") or artifact.get("artifactType")
                    if artifact_type_field == artifact_type:
                        existing_artifact_id = artifact.get("_id") or artifact.get("artifact_id")
                        logger.info(
                            f"[PERSISTENCE] Found matching artifact {existing_artifact_id} "
                            f"for agent {step.agent_id} (type-based fallback search)"
                        )
                        break
        
        return existing_artifact_id
    
    async def persist_artifact(
        self,
        ai_artifact: BaseArtifactAIGenerated,
        artifact_id: Optional[str],
        project_id: str,
        user_id: str,
        widget_id: str,
        artifact_type: str
    ) -> Optional[str]:
        """
        Persist artifact to Convex.
        
        Converts BaseArtifactAIGenerated to BaseArtifactCreate, validates,
        and creates or updates artifact in Convex.
        
        Args:
            ai_artifact: AI-generated artifact to persist
            artifact_id: Existing artifact ID (if updating)
            project_id: Project ID
            user_id: User ID
            widget_id: Widget ID
            artifact_type: Artifact type identifier
            
        Returns:
            Artifact ID or None on failure
        """
        # Use helper method to convert AI-generated artifact to Create model
        artifact_create = BaseArtifactCreate.from_ai_generated(
            ai_artifact=ai_artifact,
            project_id=project_id,
            user_id=user_id,
            widget_id=widget_id
        )
        
        # 🔍 DEBUG: Log final artifact structure before saving
        artifact_dict = artifact_create.model_dump(by_alias=True, exclude_none=True)
        logger.info(f"[PERSISTENCE] 🔍 Final artifact_dict keys: {list(artifact_dict.keys())}")
        logger.info(f"[PERSISTENCE] 🔍 Final artifact_dict['data'] type: {type(artifact_dict.get('data'))}, length: {len(artifact_dict.get('data')) if isinstance(artifact_dict.get('data'), (list, dict)) else 'N/A'}")
        logger.info(f"[PERSISTENCE] 🔍 Final artifact_dict['dataModel'] type: {type(artifact_dict.get('dataModel'))}, keys: {list(artifact_dict.get('dataModel', {}).keys()) if isinstance(artifact_dict.get('dataModel'), dict) else 'N/A'}")
        if isinstance(artifact_dict.get('data'), list) and len(artifact_dict.get('data', [])) > 0:
            logger.info(f"[PERSISTENCE] 🔍 First data item keys: {list(artifact_dict.get('data')[0].keys()) if isinstance(artifact_dict.get('data')[0], dict) else 'N/A'}")
        
        # Save to Convex using artifacts API
        persisted_artifact_id = None
        if artifact_id:
            # Update existing artifact
            update_response = await update_artifact(
                artifact_id=artifact_id,
                data=artifact_create.data,
                tags=artifact_create.tags,
                updated_by=widget_id
            )
            if update_response.success:
                persisted_artifact_id = artifact_id
                logger.info(
                    f"[PERSISTENCE] Updated artifact {persisted_artifact_id} "
                    f"(type: {artifact_type})"
                )
            else:
                logger.error(
                    f"[PERSISTENCE] Failed to update artifact {artifact_id}: {update_response.error}"
                )
        else:
            # Create new artifact
            create_response = await create_artifact(artifact_create)
            if create_response.success and create_response.data:
                persisted_artifact_id = create_response.data  # Returns artifact ID string
                logger.info(
                    f"[PERSISTENCE] Created artifact {persisted_artifact_id} "
                    f"(type: {artifact_type})"
                )
            else:
                logger.error(
                    f"[PERSISTENCE] Failed to create artifact: {create_response.error}"
                )
        
        return persisted_artifact_id


# Singleton instance
_artifact_persistence_service: Optional[ArtifactPersistenceService] = None
_persistence_lock = threading.Lock()


def get_artifact_persistence_service() -> ArtifactPersistenceService:
    """Get singleton artifact persistence service instance (thread-safe)."""
    global _artifact_persistence_service
    if _artifact_persistence_service is None:
        with _persistence_lock:
            if _artifact_persistence_service is None:
                _artifact_persistence_service = ArtifactPersistenceService()
    return _artifact_persistence_service

