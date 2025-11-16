"""
Widget Context Coordinator

Manages artifact context state across multi-agent widget execution using Redis.
Stores ONLY artifact IDs (keys) in Redis, fetches full data from Convex when needed.

This coordinator ensures agents see all artifacts in real-time without duplicate creation.
"""

import json
import logging
import threading
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.rate_limiter.redis_client import execute_with_retry, get_redis_client
from app.convex_toolkit.api.widget_artifacts_convex import get_project_artifacts
from app.agents.widget_agents.widget_operation_helpers import discover_project_artifacts

logger = logging.getLogger(__name__)


class WidgetContextCoordinator:
    """
    Coordinates artifact context across multi-agent widget execution.
    
    Uses Redis to store artifact IDs (keys only) for multi-instance coordination.
    Always fetches full artifact data from Convex when needed (never caches full data).
    """
    
    # Redis key patterns
    KEY_ARTIFACT_IDS = "widget:context:{project_id}:{execution_id}:artifact_ids"
    KEY_METADATA = "widget:context:{project_id}:{execution_id}:metadata"
    KEY_DEPENDENCY_IDS = "widget:context:{project_id}:{execution_id}:dependency_ids"
    
    # TTL: 1 hour
    TTL = 3600
    
    def __init__(self):
        """Initialize coordinator with context enrichment service."""
        self.context_enrichment_service = context_enrichment_service
    
    def _get_artifact_ids_key(self, project_id: str, execution_id: str) -> str:
        """Get Redis key for artifact IDs set."""
        return self.KEY_ARTIFACT_IDS.format(project_id=project_id, execution_id=execution_id)
    
    def _get_metadata_key(self, project_id: str, execution_id: str) -> str:
        """Get Redis key for metadata hash."""
        return self.KEY_METADATA.format(project_id=project_id, execution_id=execution_id)
    
    def _get_dependency_ids_key(self, project_id: str, execution_id: str) -> str:
        """Get Redis key for dependency IDs set."""
        return self.KEY_DEPENDENCY_IDS.format(project_id=project_id, execution_id=execution_id)
    
    async def initialize_context(
        self,
        project_id: str,
        user_id: str,
        execution_id: str,
        initial_artifacts: List[Dict[str, Any]]
    ) -> bool:
        """
        Initialize context with initial artifacts.
        
        Extracts artifact IDs and stores them in Redis (keys only).
        Stores minimal metadata (type, created_at) in Redis hash.
        
        Args:
            project_id: Project ID
            user_id: User ID
            execution_id: Execution ID
            initial_artifacts: List of artifact dicts (from Convex)
        
        Returns:
            bool: True if successful
        """
        try:
            artifact_ids_key = self._get_artifact_ids_key(project_id, execution_id)
            metadata_key = self._get_metadata_key(project_id, execution_id)
            
            # Extract artifact IDs
            artifact_ids = []
            metadata_dict = {}
            
            for artifact in initial_artifacts:
                artifact_id = artifact.get("_id") or artifact.get("id")
                if artifact_id:
                    artifact_ids.append(str(artifact_id))
                    # Store minimal metadata only (type, created_at)
                    metadata_dict[str(artifact_id)] = json.dumps({
                        "type": artifact.get("type", "unknown"),
                        "created_at": artifact.get("_creationTime", artifact.get("createdAt", int(datetime.now().timestamp() * 1000)))
                    })
            
            if not artifact_ids:
                logger.debug(f"[WidgetContext] No artifacts to initialize for {project_id}:{execution_id}")
                return True
            
            # Store IDs in Redis set and metadata in hash (with TTL)
            async def _init_operation(client):
                # Add all artifact IDs to set
                if artifact_ids:
                    await client.sadd(artifact_ids_key, *artifact_ids)
                    await client.expire(artifact_ids_key, self.TTL)
                
                # Store metadata in hash
                if metadata_dict:
                    await client.hset(metadata_key, mapping=metadata_dict)
                    await client.expire(metadata_key, self.TTL)
                
                return True
            
            result = await execute_with_retry(_init_operation)
            if result:
                logger.info(
                    f"[WidgetContext] Initialized context - project: {project_id}, "
                    f"execution: {execution_id}, artifacts: {len(artifact_ids)}"
                )
            return bool(result)
            
        except Exception as e:
            logger.error(
                f"[WidgetContext] Failed to initialize context: {e}",
                exc_info=True
            )
            return False
    
    async def register_artifact(
        self,
        artifact_id: str,
        artifact_type: str,
        agent_id: str,
        project_id: str,
        execution_id: str
    ) -> bool:
        """
        Register a new artifact in context.
        
        Adds artifact ID to Redis set and stores minimal metadata in hash.
        
        Args:
            artifact_id: Artifact ID
            artifact_type: Artifact type
            agent_id: Agent ID that created the artifact
            project_id: Project ID
            execution_id: Execution ID
        
        Returns:
            bool: True if successful
        """
        try:
            artifact_ids_key = self._get_artifact_ids_key(project_id, execution_id)
            metadata_key = self._get_metadata_key(project_id, execution_id)
            
            async def _register_operation(client):
                # Add artifact ID to set
                await client.sadd(artifact_ids_key, str(artifact_id))
                await client.expire(artifact_ids_key, self.TTL)
                
                # Store minimal metadata in hash
                metadata = {
                    "type": artifact_type,
                    "agent_id": agent_id,
                    "created_at": int(datetime.now().timestamp() * 1000)
                }
                await client.hset(metadata_key, str(artifact_id), json.dumps(metadata))
                await client.expire(metadata_key, self.TTL)
                
                return True
            
            result = await execute_with_retry(_register_operation)
            if result:
                logger.debug(
                    f"[WidgetContext] Registered artifact - id: {artifact_id}, "
                    f"type: {artifact_type}, project: {project_id}"
                )
            return bool(result)
            
        except Exception as e:
            logger.error(
                f"[WidgetContext] Failed to register artifact: {e}",
                exc_info=True
            )
            return False
    
    async def refresh_artifacts(
        self,
        project_id: str,
        user_id: str,
        execution_id: str
    ) -> bool:
        """
        Refresh artifact IDs from Convex.
        
        Fetches latest artifacts from Convex and updates Redis with latest IDs.
        
        Args:
            project_id: Project ID
            user_id: User ID
            execution_id: Execution ID
        
        Returns:
            bool: True if successful
        """
        try:
            # Fetch latest artifacts from Convex
            artifacts = await discover_project_artifacts(project_id, user_id)
            
            if not artifacts:
                logger.debug(f"[WidgetContext] No artifacts found for project {project_id}")
                return True
            
            # Extract IDs and metadata
            artifact_ids = []
            metadata_dict = {}
            
            for artifact in artifacts:
                artifact_id = artifact.get("_id") or artifact.get("id")
                if artifact_id:
                    artifact_ids.append(str(artifact_id))
                    metadata_dict[str(artifact_id)] = json.dumps({
                        "type": artifact.get("type", "unknown"),
                        "created_at": artifact.get("_creationTime", artifact.get("createdAt", int(datetime.now().timestamp() * 1000)))
                    })
            
            if not artifact_ids:
                return True
            
            artifact_ids_key = self._get_artifact_ids_key(project_id, execution_id)
            metadata_key = self._get_metadata_key(project_id, execution_id)
            
            # Update Redis (merge with existing)
            async def _refresh_operation(client):
                # Add all artifact IDs to set (SADD merges with existing)
                if artifact_ids:
                    await client.sadd(artifact_ids_key, *artifact_ids)
                    await client.expire(artifact_ids_key, self.TTL)
                
                # Update metadata hash
                if metadata_dict:
                    await client.hset(metadata_key, mapping=metadata_dict)
                    await client.expire(metadata_key, self.TTL)
                
                return True
            
            result = await execute_with_retry(_refresh_operation)
            if result:
                logger.info(
                    f"[WidgetContext] Refreshed artifacts - project: {project_id}, "
                    f"execution: {execution_id}, artifacts: {len(artifact_ids)}"
                )
            return bool(result)
            
        except Exception as e:
            logger.error(
                f"[WidgetContext] Failed to refresh artifacts: {e}",
                exc_info=True
            )
            return False
    
    async def get_context_for_agent(
        self,
        agent_id: str,
        step: str,
        dependencies: Optional[List[str]],
        project_id: str,
        user_id: str,
        execution_id: str
    ) -> Dict[str, Any]:
        """
        Get enriched context for agent execution.
        
        Reads artifact IDs from Redis, fetches A2A notes, extracts artifact IDs from notes,
        then fetches full artifact data from Convex using all collected IDs.
        NEVER returns data from Redis - always fetches fresh from Convex.
        
        Args:
            agent_id: Agent ID
            step: Execution step
            dependencies: Optional list of dependency artifact IDs
            project_id: Project ID
            user_id: User ID
            execution_id: Execution ID
        
        Returns:
            Dict with enriched context (including artifacts)
        """
        try:
            artifact_ids_key = self._get_artifact_ids_key(project_id, execution_id)
            dependency_ids_key = self._get_dependency_ids_key(project_id, execution_id)
            
            # Read artifact IDs from Redis set
            async def _read_ids_operation(client):
                # Get artifact IDs from set
                artifact_ids = await client.smembers(artifact_ids_key)
                artifact_ids = [aid.decode() if isinstance(aid, bytes) else str(aid) for aid in artifact_ids]
                
                # Get dependency IDs if dependencies provided
                dependency_ids = []
                if dependencies:
                    # Store dependency IDs in set
                    await client.sadd(dependency_ids_key, *[str(dep) for dep in dependencies])
                    await client.expire(dependency_ids_key, self.TTL)
                    dep_ids = await client.smembers(dependency_ids_key)
                    dependency_ids = [did.decode() if isinstance(did, bytes) else str(did) for did in dep_ids]
                
                return artifact_ids, dependency_ids
            
            artifact_ids, dependency_ids = await execute_with_retry(_read_ids_operation) or ([], [])
            
            # Fetch A2A notes via context enrichment service
            enrichment_result = await self.context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message="",  # Empty message for A2A notes only
                use_vector_search=False,  # Skip vector search
                include_user_info=False,  # Skip user info
                project_id=project_id,
                include_a2a_notes=True,  # Fetch A2A notes
                include_artifacts=False  # We'll fetch artifacts ourselves
            )
            
            # Extract artifact IDs from A2A notes (parse metadata.artifactId)
            a2a_artifact_ids = []
            a2a_notes = enrichment_result.get("a2a_notes", [])
            for note in a2a_notes:
                metadata = note.get("metadata", {})
                artifact_id = metadata.get("artifactId")
                if artifact_id:
                    a2a_artifact_ids.append(str(artifact_id))
            
            # Collect all artifact IDs (from Redis, dependencies, A2A notes)
            all_artifact_ids = set(artifact_ids)
            all_artifact_ids.update(dependency_ids)
            all_artifact_ids.update(a2a_artifact_ids)
            
            # CRITICAL: Fetch full artifact data from Convex using all collected IDs
            artifacts = []
            if all_artifact_ids:
                # Fetch all artifacts for project, then filter to our IDs
                response = await get_project_artifacts(project_id=project_id, user_id=user_id, limit=100)
                if response.success and response.data:
                    all_project_artifacts = response.data
                    # Filter to only artifacts we care about
                    artifacts = [
                        art for art in all_project_artifacts
                        if (art.get("_id") or art.get("id")) in all_artifact_ids
                    ]
            
            # Use context enrichment service for final context (with artifacts)
            final_context = await self.context_enrichment_service.enrich_context(
                user_id=user_id,
                user_message="",  # Empty message
                use_vector_search=False,
                include_user_info=False,
                project_id=project_id,
                include_a2a_notes=True,
                include_artifacts=True  # Enable artifact fetching
            )
            
            # Merge our fetched artifacts into the context
            final_context["existing_artifacts"] = artifacts
            final_context["enrichment_metadata"]["artifact_count"] = len(artifacts)
            final_context["enrichment_metadata"]["artifacts_fetched"] = True
            
            logger.debug(
                f"[WidgetContext] Context for agent - agent: {agent_id}, "
                f"project: {project_id}, artifacts: {len(artifacts)}"
            )
            
            return final_context
            
        except Exception as e:
            logger.error(
                f"[WidgetContext] Failed to get context for agent: {e}",
                exc_info=True
            )
            # Return empty context on error
            return {
                "existing_artifacts": [],
                "enrichment_metadata": {
                    "artifacts_fetched": False,
                    "artifact_count": 0
                }
            }
    
    async def cleanup(
        self,
        project_id: str,
        execution_id: str
    ) -> bool:
        """
        Clean up Redis keys for execution.
        
        Deletes all Redis keys matching pattern: widget:context:{project_id}:{execution_id}:*
        
        Args:
            project_id: Project ID
            execution_id: Execution ID
        
        Returns:
            bool: True if successful
        """
        try:
            pattern = f"widget:context:{project_id}:{execution_id}:*"
            
            async def _cleanup_operation(client):
                # Use SCAN to find keys matching pattern (safe for production)
                cursor = 0
                deleted_count = 0
                
                while True:
                    cursor, keys = await client.scan(cursor, match=pattern, count=100)
                    if keys:
                        # Use pipeline for atomic batch deletion
                        pipeline = client.pipeline()
                        for key in keys:
                            pipeline.delete(key)
                        results = await pipeline.execute()
                        deleted_count += sum(results)
                    
                    if cursor == 0:
                        break
                
                return deleted_count
            
            result = await execute_with_retry(_cleanup_operation)
            if result:
                logger.info(
                    f"[WidgetContext] Cleaned up context - project: {project_id}, "
                    f"execution: {execution_id}, deleted: {result} keys"
                )
            return bool(result)
            
        except Exception as e:
            logger.error(
                f"[WidgetContext] Failed to cleanup context: {e}",
                exc_info=True
            )
            return False


# Singleton instance
_widget_context_coordinator: Optional[WidgetContextCoordinator] = None
_coordinator_lock = threading.Lock()


def get_widget_context_coordinator() -> WidgetContextCoordinator:
    """Get singleton coordinator instance (thread-safe)."""
    global _widget_context_coordinator
    if _widget_context_coordinator is None:
        with _coordinator_lock:
            if _widget_context_coordinator is None:
                _widget_context_coordinator = WidgetContextCoordinator()
    return _widget_context_coordinator

