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
import time
from typing import Dict, Any, Optional, List
from app.models.artifacts import ArtifactCreate, ArtifactMetadataCreate
from app.convex_toolkit.api.artifacts_convex import (
    create_artifact,
    create_artifacts_batch,
    update_artifact,
    delete_artifact,
    get_project_artifacts,
    get_artifact_by_id
)
from app.services.artifact_lock_service import get_artifact_lock_service
from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
from app.background_jobs.types.job_types import JobType, JobPriority

logger = logging.getLogger(__name__)


class UnifiedArtifactService:
    """
    Unified service for all artifact operations.
    
    PHASE 3: This is the new Gold Standard for artifact operations.
    All artifact create/update/delete operations should use this service.
    """
    
    def __init__(self):
        self._lock_service = get_artifact_lock_service()
    
    def _create_error_context(
        self,
        operation: str,
        artifact_id: Optional[str] = None,
        project_id: Optional[str] = None,
        error_type: Optional[str] = None,
        additional_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Create structured error context for logging and error responses.
        
        Args:
            operation: Operation type (create, update, delete, get)
            artifact_id: Optional artifact ID
            project_id: Optional project ID
            error_type: Optional error type (network, validation, conflict, etc.)
            additional_context: Optional additional context
        
        Returns:
            Dict with error context
        """
        context = {
            "operation": operation,
            "error_type": error_type,
            "timestamp": int(time.time() * 1000)
        }
        
        if artifact_id:
            context["artifact_id"] = artifact_id
        if project_id:
            context["project_id"] = project_id
        if additional_context:
            context.update(additional_context)
        
        return context
    
    def _get_user_friendly_error_message(
        self,
        error: Exception,
        operation: str,
        error_type: Optional[str] = None
    ) -> str:
        """
        Get user-friendly error message from exception.
        
        Args:
            error: Exception object
            operation: Operation type
            error_type: Error type (network, validation, conflict, etc.)
        
        Returns:
            User-friendly error message
        """
        error_str = str(error)
        error_class = type(error).__name__
        
        # Network errors
        if "Connection" in error_class or "timeout" in error_str.lower() or "network" in error_str.lower():
            return f"Network error: Unable to {operation} artifact. Please check your connection and try again."
        
        # Validation errors
        if "validation" in error_str.lower() or "invalid" in error_str.lower() or "ValueError" in error_class:
            return f"Validation error: Invalid data provided for {operation} operation. Please check your input."
        
        # Permission errors
        if "permission" in error_str.lower() or "unauthorized" in error_str.lower() or "forbidden" in error_str.lower():
            return f"Permission error: You don't have permission to {operation} this artifact."
        
        # Not found errors
        if "not found" in error_str.lower() or "NotFound" in error_class:
            return f"Artifact not found: The artifact you're trying to {operation} doesn't exist."
        
        # Conflict errors
        if "conflict" in error_str.lower() or "CONFLICT" in error_str:
            return f"Conflict error: The artifact was modified by another process. Please refresh and try again."
        
        # Generic error with operation context
        return f"Error during {operation} operation: {error_str}"
    
    def _handle_error(
        self,
        error: Exception,
        operation: str,
        artifact_id: Optional[str] = None,
        project_id: Optional[str] = None,
        additional_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Handle error with structured context and user-friendly message.
        
        Args:
            error: Exception object
            operation: Operation type
            artifact_id: Optional artifact ID
            project_id: Optional project ID
            additional_context: Optional additional context
        
        Returns:
            Dict with error response
        """
        # Determine error type
        error_type = "unknown"
        error_str = str(error)
        error_class = type(error).__name__
        
        if "Connection" in error_class or "timeout" in error_str.lower():
            error_type = "network"
        elif "validation" in error_str.lower() or "ValueError" in error_class:
            error_type = "validation"
        elif "permission" in error_str.lower() or "unauthorized" in error_str.lower():
            error_type = "permission"
        elif "not found" in error_str.lower() or "NotFound" in error_class:
            error_type = "not_found"
        elif "conflict" in error_str.lower() or "CONFLICT" in error_str:
            error_type = "conflict"
        
        # Create error context
        error_context = self._create_error_context(
            operation=operation,
            artifact_id=artifact_id,
            project_id=project_id,
            error_type=error_type,
            additional_context=additional_context
        )
        
        # Get user-friendly message
        user_message = self._get_user_friendly_error_message(error, operation, error_type)
        
        # Log with structured context
        logger.error(
            f"[UNIFIED_ARTIFACT] ❌ Error during {operation} operation",
            extra={
                "error_context": error_context,
                "error_class": error_class,
                "error_message": error_str
            },
            exc_info=True
        )
        
        return {
            "success": False,
            "error": user_message,
            "error_type": error_type,
            "error_context": error_context,
            "technical_error": error_str  # For debugging
        }
    
    def _merge_data(
        self,
        existing_data: Any,
        new_data: Any,
        merge_strategy: str
    ) -> Any:
        """
        Merge existing data with new data based on strategy.
        
        Args:
            existing_data: Current artifact data
            new_data: New data to merge
            merge_strategy: "overwrite", "merge", or "user_precedence"
        
        Returns:
            Merged data
        """
        if merge_strategy == "overwrite":
            # Simply replace existing data with new data
            return new_data
        
        elif merge_strategy == "merge":
            # Deep merge data structures
            if isinstance(existing_data, dict) and isinstance(new_data, dict):
                # Deep merge dictionaries
                merged = existing_data.copy()
                for key, value in new_data.items():
                    if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
                        # Recursively merge nested dicts
                        merged[key] = self._merge_data(merged[key], value, "merge")
                    else:
                        # Overwrite or add new key
                        merged[key] = value
                return merged
            elif isinstance(existing_data, list) and isinstance(new_data, list):
                # Merge lists: combine unique items
                merged = existing_data.copy()
                for item in new_data:
                    if item not in merged:
                        merged.append(item)
                return merged
            else:
                # Different types or not mergeable: overwrite
                return new_data
        
        elif merge_strategy == "user_precedence":
            # User edits take precedence (handled at edit_source level, not here)
            # For data merging, this is same as overwrite
            return new_data
        
        else:
            # Unknown strategy: default to overwrite
            logger.warning(f"[UNIFIED_ARTIFACT] Unknown merge strategy: {merge_strategy}, using overwrite")
            return new_data
    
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
        operation_start_time = time.time()
        operation_context = {
            "operation": "create",
            "artifact_type": artifact.type,
            "edit_source": edit_source,
            "project_id": artifact.project_id
        }
        
        logger.info(
            f"[UNIFIED_ARTIFACT] 🚀 Starting artifact creation",
            extra={"operation_context": operation_context}
        )
        
        try:
            # Set edit_source in metadata
            artifact.metadata.edit_source = edit_source
            
            response = await create_artifact(artifact)
            operation_duration = time.time() - operation_start_time
            
            if response.success and response.data:
                artifact_id = response.data
                operation_context.update({
                    "artifact_id": artifact_id,
                    "duration_ms": int(operation_duration * 1000),
                    "status": "success"
                })
                logger.info(
                    f"[UNIFIED_ARTIFACT] ✅ Created artifact {artifact_id} "
                    f"(type: {artifact.type}, source: {edit_source}, duration: {operation_duration:.3f}s)",
                    extra={"operation_context": operation_context}
                )
                return {
                    "success": True,
                    "artifact_id": artifact_id,
                    "error": None
                }
            else:
                error_context = self._create_error_context(
                    operation="create",
                    project_id=artifact.project_id,
                    error_type="api_error",
                    additional_context={"artifact_type": artifact.type, "edit_source": edit_source}
                )
                logger.error(
                    f"[UNIFIED_ARTIFACT] ❌ Failed to create artifact",
                    extra={"error_context": error_context, "api_error": response.error}
                )
                return {
                    "success": False,
                    "artifact_id": None,
                    "error": f"Failed to create artifact: {response.error}",
                    "error_type": "api_error",
                    "error_context": error_context
                }
                
        except Exception as e:
            error_response = self._handle_error(
                error=e,
                operation="create",
                project_id=artifact.project_id if artifact else None,
                additional_context={"artifact_type": artifact.type if artifact else None, "edit_source": edit_source}
            )
            error_response["artifact_id"] = None
            return error_response
    
    async def create_artifacts_batch(
        self,
        artifacts: List[ArtifactCreate],
        edit_source: str = "system"
    ) -> Dict[str, Any]:
        """
        Create multiple artifacts in batch.
        
        Args:
            artifacts: List of ArtifactCreate models
            edit_source: Edit source ("system", "widget", or "user")
        
        Returns:
            Dict with success, artifact_ids, error
        """
        operation_start_time = time.time()
        operation_context = {
            "operation": "create_batch",
            "artifact_count": len(artifacts),
            "edit_source": edit_source,
            "project_ids": list(set(a.project_id for a in artifacts)) if artifacts else []
        }
        
        logger.info(
            f"[UNIFIED_ARTIFACT] 🚀 Starting batch artifact creation ({len(artifacts)} artifacts)",
            extra={"operation_context": operation_context}
        )
        
        try:
            # Set edit_source in metadata for all artifacts
            for artifact in artifacts:
                artifact.metadata.edit_source = edit_source
            
            response = await create_artifacts_batch(artifacts)
            operation_duration = time.time() - operation_start_time
            
            if response.success and response.data:
                artifact_ids = response.data
                operation_context.update({
                    "artifact_ids": artifact_ids,
                    "duration_ms": int(operation_duration * 1000),
                    "status": "success",
                    "created_count": len(artifact_ids)
                })
                logger.info(
                    f"[UNIFIED_ARTIFACT] ✅ Created {len(artifact_ids)} artifacts in batch "
                    f"(source: {edit_source}, duration: {operation_duration:.3f}s)",
                    extra={"operation_context": operation_context}
                )
                return {
                    "success": True,
                    "artifact_ids": artifact_ids,
                    "error": None
                }
            else:
                error_context = self._create_error_context(
                    operation="create_batch",
                    error_type="api_error",
                    additional_context={"artifact_count": len(artifacts), "edit_source": edit_source}
                )
                logger.error(
                    f"[UNIFIED_ARTIFACT] ❌ Failed to create artifacts batch",
                    extra={"error_context": error_context, "api_error": response.error}
                )
                return {
                    "success": False,
                    "artifact_ids": [],
                    "error": f"Failed to create artifacts batch: {response.error}",
                    "error_type": "api_error",
                    "error_context": error_context
                }
                
        except Exception as e:
            error_response = self._handle_error(
                error=e,
                operation="create_batch",
                additional_context={"artifact_count": len(artifacts), "edit_source": edit_source}
            )
            error_response["artifact_ids"] = []
            return error_response
    
    async def update_artifact(
        self,
        artifact_id: str,
        data: Optional[Any] = None,
        data_model: Optional[Any] = None,  # ✅ NEW: Allow dataModel updates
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
            data_model: New artifact dataModel structure
            tags: New tags
            updated_by: Widget/user ID making update
            edit_source: Edit source ("widget" or "user")
            expected_version: Optional expected version for optimistic concurrency control
            merge_strategy: How to handle conflicts ("overwrite", "merge", "user_precedence")
        
        Returns:
            Dict with success, error, conflict_info
        """
        operation_start_time = time.time()
        operation_context = {
            "operation": "update",
            "artifact_id": artifact_id,
            "updated_by": updated_by,
            "edit_source": edit_source,
            "merge_strategy": merge_strategy,
            "has_expected_version": expected_version is not None
        }
        
        logger.info(
            f"[UNIFIED_ARTIFACT] 🚀 Starting artifact update",
            extra={"operation_context": operation_context}
        )
        
        try:
            # PHASE 3: Use per-artifact locking with conflict resolution
            lock_acquisition_start = time.time()
            async with self._lock_service.locked_by_artifact_id(artifact_id):
                lock_acquisition_duration = time.time() - lock_acquisition_start
                operation_context["lock_acquisition_ms"] = int(lock_acquisition_duration * 1000)
                
                logger.info(
                    f"[UNIFIED_ARTIFACT] 🔒 Acquired lock for artifact {artifact_id} "
                    f"(source: {edit_source}, by: {updated_by}, lock_duration: {lock_acquisition_duration:.3f}s)",
                    extra={"operation_context": operation_context}
                )
                
                # Fetch current artifact to check version and merge data if needed
                fetch_start = time.time()
                # Use updated_by as user_id for fetching artifact (required by Convex endpoint)
                current_artifact_response = await get_artifact_by_id(artifact_id, updated_by if updated_by else "system")
                fetch_duration = time.time() - fetch_start
                operation_context["fetch_duration_ms"] = int(fetch_duration * 1000)
                
                if not current_artifact_response.success or not current_artifact_response.data:
                    error_context = self._create_error_context(
                        operation="update",
                        artifact_id=artifact_id,
                        error_type="not_found",
                        additional_context={"updated_by": updated_by, "edit_source": edit_source}
                    )
                    logger.error(
                        f"[UNIFIED_ARTIFACT] ❌ Failed to fetch artifact for conflict resolution",
                        extra={"error_context": error_context}
                    )
                    return {
                        "success": False,
                        "error": "Artifact not found: The artifact you're trying to update doesn't exist.",
                        "error_type": "not_found",
                        "error_context": error_context,
                        "conflict_info": None
                    }
                
                current_artifact = current_artifact_response.data
                current_version = current_artifact.get("metadata", {}).get("version", 1)
                current_edit_source = current_artifact.get("metadata", {}).get("editSource", "widget")
                current_data = current_artifact.get("data", {})
                
                # Check for version conflict if expected_version is provided
                if expected_version is not None and current_version != expected_version:
                    operation_context.update({
                        "conflict_detected": True,
                        "expected_version": expected_version,
                        "current_version": current_version,
                        "conflict_resolution_strategy": merge_strategy
                    })
                    logger.warning(
                        f"[UNIFIED_ARTIFACT] ⚠️ Version conflict detected for {artifact_id}. "
                        f"Expected: {expected_version}, Current: {current_version}. "
                        f"Merge strategy: {merge_strategy}",
                        extra={"operation_context": operation_context}
                    )
                    
                    # Apply merge strategy for user_precedence
                    if merge_strategy == "user_precedence":
                        # User edits take precedence over widget edits
                        if edit_source == "user" and current_edit_source == "widget":
                            # User edit wins: use new data as-is
                            operation_context.update({
                                "user_precedence_applied": True,
                                "precedence_reason": "user_edit_over_widget"
                            })
                            logger.info(
                                f"[UNIFIED_ARTIFACT] User edit takes precedence over widget edit "
                                f"for artifact {artifact_id}",
                                extra={"operation_context": operation_context}
                            )
                            merged_data = data if data is not None else current_data
                        elif edit_source == "widget" and current_edit_source == "user":
                            # User edit already exists: keep current data, don't overwrite
                            operation_context.update({
                                "user_precedence_applied": True,
                                "precedence_reason": "widget_rejected_user_exists",
                                "rejected": True
                            })
                            operation_duration = time.time() - operation_start_time
                            operation_context["duration_ms"] = int(operation_duration * 1000)
                            logger.warning(
                                f"[UNIFIED_ARTIFACT] Widget edit rejected: user edit exists "
                                f"for artifact {artifact_id} (duration: {operation_duration:.3f}s)",
                                extra={"operation_context": operation_context}
                            )
                            return {
                                "success": False,
                                "error": "User edit takes precedence: This artifact was edited by a user and cannot be modified by widgets.",
                                "error_type": "user_precedence",
                                "error_context": operation_context,
                                "conflict_info": {
                                    "artifact_id": artifact_id,
                                    "merge_strategy": merge_strategy,
                                    "message": "User edit takes precedence over widget edit",
                                    "current_version": current_version,
                                    "expected_version": expected_version,
                                    "resolved": False
                                }
                            }
                        else:
                            # Same edit source: apply merge strategy
                            operation_context.update({
                                "user_precedence_applied": False,
                                "precedence_reason": "same_edit_source"
                            })
                            merged_data = self._merge_data(current_data, data, "merge") if data is not None else current_data
                    else:
                        # Apply merge strategy (overwrite or merge)
                        merged_data = self._merge_data(current_data, data, merge_strategy) if data is not None else current_data
                    
                    # Merge tags if provided
                    merged_tags = tags
                    if tags is not None and merge_strategy == "merge":
                        current_tags = current_artifact.get("tags", []) or []
                        merged_tags = list(set(current_tags + tags))  # Combine unique tags
                    
                    # Update with merged data (no version check, we've already handled the conflict)
                    update_response = await update_artifact(
                        artifact_id=artifact_id,
                        data=merged_data,
                        data_model=data_model,  # ✅ NEW: Pass dataModel through
                        tags=merged_tags,
                        updated_by=updated_by,
                        edit_source=edit_source,
                        expected_version=None  # Don't check version again
                    )
                    
                    if update_response.success:
                        operation_duration = time.time() - operation_start_time
                        operation_context.update({
                            "duration_ms": int(operation_duration * 1000),
                            "status": "success",
                            "conflict_resolved": True,
                            "previous_version": current_version,
                            "new_version": current_version + 1
                        })
                        logger.info(
                            f"[UNIFIED_ARTIFACT] ✅ Resolved conflict and updated artifact {artifact_id} "
                            f"using {merge_strategy} strategy (duration: {operation_duration:.3f}s)",
                            extra={"operation_context": operation_context}
                        )
                        
                        # Email artifact hook: Schedule email send job if status changed to "sent" or "scheduled"
                        if current_artifact.get("type") == "email" and merged_data:
                            await self._handle_email_status_change(
                                artifact_id=artifact_id,
                                current_data=current_data,
                                new_data=merged_data,
                                user_id=updated_by if edit_source == "user" else None
                            )
                        
                        return {
                            "success": True,
                            "error": None,
                            "conflict_info": {
                                "resolved": True,
                                "merge_strategy": merge_strategy,
                                "previous_version": current_version,
                                "new_version": current_version + 1
                            }
                        }
                    else:
                        error_context = self._create_error_context(
                            operation="update",
                            artifact_id=artifact_id,
                            error_type="api_error",
                            additional_context={
                                "updated_by": updated_by,
                                "edit_source": edit_source,
                                "merge_strategy": merge_strategy,
                                "after_conflict_resolution": True
                            }
                        )
                        logger.error(
                            f"[UNIFIED_ARTIFACT] ❌ Failed to update artifact after conflict resolution",
                            extra={"error_context": error_context, "api_error": update_response.error}
                        )
                        return {
                            "success": False,
                            "error": f"Failed to update artifact after conflict resolution: {update_response.error}",
                            "error_type": "api_error",
                            "error_context": error_context,
                            "conflict_info": {
                                "resolved": False,
                                "merge_strategy": merge_strategy
                            }
                        }
                else:
                    # No version conflict or no expected_version: proceed with normal update
                    # Apply merge strategy if data is provided and merge_strategy is "merge"
                    final_data = data
                    if data is not None and merge_strategy == "merge":
                        final_data = self._merge_data(current_data, data, "merge")
                    
                    final_tags = tags
                    if tags is not None and merge_strategy == "merge":
                        current_tags = current_artifact.get("tags", []) or []
                        final_tags = list(set(current_tags + tags))  # Combine unique tags
                    
                    # Update artifact with edit_source tracking
                    update_response = await update_artifact(
                        artifact_id=artifact_id,
                        data=final_data,
                        data_model=data_model,  # ✅ NEW: Pass dataModel through
                        tags=final_tags,
                        updated_by=updated_by,
                        edit_source=edit_source,
                        expected_version=expected_version
                    )
                    
                    if update_response.success:
                        operation_duration = time.time() - operation_start_time
                        operation_context.update({
                            "duration_ms": int(operation_duration * 1000),
                            "status": "success",
                            "conflict_detected": False
                        })
                        logger.info(
                            f"[UNIFIED_ARTIFACT] ✅ Updated artifact {artifact_id} "
                            f"(source: {edit_source}, by: {updated_by}, duration: {operation_duration:.3f}s)",
                            extra={"operation_context": operation_context}
                        )
                        
                        # Email artifact hook: Schedule email send job if status changed to "sent" or "scheduled"
                        if current_artifact.get("type") == "email" and final_data:
                            await self._handle_email_status_change(
                                artifact_id=artifact_id,
                                current_data=current_data,
                                new_data=final_data,
                                user_id=updated_by if edit_source == "user" else None
                            )
                        
                        return {
                            "success": True,
                            "error": None,
                            "conflict_info": None
                        }
                    else:
                        error_context = self._create_error_context(
                            operation="update",
                            artifact_id=artifact_id,
                            error_type="api_error",
                            additional_context={
                                "updated_by": updated_by,
                                "edit_source": edit_source,
                                "merge_strategy": merge_strategy
                            }
                        )
                        logger.error(
                            f"[UNIFIED_ARTIFACT] ❌ Failed to update artifact",
                            extra={"error_context": error_context, "api_error": update_response.error}
                        )
                        return {
                            "success": False,
                            "error": f"Failed to update artifact: {update_response.error}",
                            "error_type": "api_error",
                            "error_context": error_context,
                            "conflict_info": None
                        }
                
        except Exception as e:
            error_response = self._handle_error(
                error=e,
                operation="update",
                artifact_id=artifact_id,
                additional_context={"updated_by": updated_by, "edit_source": edit_source, "merge_strategy": merge_strategy}
            )
            error_response["conflict_info"] = None
            return error_response
    
    async def _handle_email_status_change(
        self,
        artifact_id: str,
        current_data: Dict[str, Any],
        new_data: Dict[str, Any],
        user_id: Optional[str]
    ):
        """
        Handle email artifact status changes - schedule email send jobs and track scheduled sends.
        
        Phase 7: Records scheduled sends in scheduledSends array for visibility.
        Only schedules jobs when status changes from "draft" to "sent" or "scheduled".
        This ensures emails are only sent when user explicitly approves.
        
        Args:
            artifact_id: Artifact ID
            current_data: Current artifact data (before update)
            new_data: New artifact data (after update)
            user_id: User ID (for job payload)
        """
        try:
            current_status = current_data.get("status", "draft")
            new_status = new_data.get("status", "draft")
            
            # Only schedule if status changed from draft to sent/scheduled
            if current_status == "draft" and new_status in ("sent", "scheduled"):
                scheduler = get_delayed_job_scheduler()
                
                if new_status == "sent":
                    # Immediate send - schedule with delay_seconds=0
                    logger.info(f"[UNIFIED_ARTIFACT] Scheduling immediate email send for artifact {artifact_id}")
                    await scheduler.schedule_delayed_job(
                        job_type=JobType.EMAIL_SEND,
                        user_id=user_id or "system",
                        payload={"artifact_id": artifact_id},
                        delay_seconds=0,
                        priority=JobPriority.NORMAL
                    )
                elif new_status == "scheduled":
                    # Scheduled send - calculate delay and add to scheduledSends array
                    scheduled_at = new_data.get("scheduledAt")
                    if scheduled_at:
                        # Phase 7: Add entry to scheduledSends array
                        scheduled_sends: List[Dict[str, Any]] = new_data.get("scheduledSends", []) or []
                        scheduled_sends.append({
                            "scheduledAt": scheduled_at,
                            "to": new_data.get("to", ""),
                            "subject": new_data.get("subject", ""),
                            "status": "pending"
                        })
                        
                        # Update artifact to add scheduled send entry
                        await update_artifact(
                            artifact_id=artifact_id,
                            data={
                                **new_data,
                                "scheduledSends": scheduled_sends
                            },
                            updated_by=user_id or "system",
                            edit_source="system"
                        )
                        
                        delay_seconds = int(scheduled_at - time.time())
                        if delay_seconds > 0:
                            logger.info(
                                f"[UNIFIED_ARTIFACT] Scheduling email send for artifact {artifact_id} "
                                f"in {delay_seconds} seconds (added to scheduledSends)"
                            )
                            await scheduler.schedule_delayed_job(
                                job_type=JobType.EMAIL_SEND,
                                user_id=user_id or "system",
                                payload={"artifact_id": artifact_id},
                                delay_seconds=delay_seconds,
                                priority=JobPriority.NORMAL
                            )
                        else:
                            logger.warning(
                                f"[UNIFIED_ARTIFACT] Scheduled time {scheduled_at} is in the past, "
                                f"scheduling immediate send for artifact {artifact_id}"
                            )
                            await scheduler.schedule_delayed_job(
                                job_type=JobType.EMAIL_SEND,
                                user_id=user_id or "system",
                                payload={"artifact_id": artifact_id},
                                delay_seconds=0,
                                priority=JobPriority.NORMAL
                            )
                    else:
                        logger.warning(
                            f"[UNIFIED_ARTIFACT] Email artifact {artifact_id} marked as scheduled "
                            f"but no scheduledAt timestamp provided"
                        )
        except Exception as e:
            logger.error(
                f"[UNIFIED_ARTIFACT] Error handling email status change for artifact {artifact_id}: {str(e)}",
                exc_info=True
            )
            # Don't fail the update - email hook is non-critical
    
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
        operation_start_time = time.time()
        operation_context = {
            "operation": "delete",
            "artifact_id": artifact_id
        }
        
        logger.info(
            f"[UNIFIED_ARTIFACT] 🚀 Starting artifact deletion",
            extra={"operation_context": operation_context}
        )
        
        try:
            response = await delete_artifact(artifact_id)
            operation_duration = time.time() - operation_start_time
            
            if response.success:
                operation_context.update({
                    "duration_ms": int(operation_duration * 1000),
                    "status": "success"
                })
                logger.info(
                    f"[UNIFIED_ARTIFACT] ✅ Deleted artifact {artifact_id} (duration: {operation_duration:.3f}s)",
                    extra={"operation_context": operation_context}
                )
                return {
                    "success": True,
                    "error": None
                }
            else:
                error_context = self._create_error_context(
                    operation="delete",
                    artifact_id=artifact_id,
                    error_type="api_error"
                )
                logger.error(
                    f"[UNIFIED_ARTIFACT] ❌ Failed to delete artifact",
                    extra={"error_context": error_context, "api_error": response.error}
                )
                return {
                    "success": False,
                    "error": f"Failed to delete artifact: {response.error}",
                    "error_type": "api_error",
                    "error_context": error_context
                }
                
        except Exception as e:
            return self._handle_error(
                error=e,
                operation="delete",
                artifact_id=artifact_id
            )
    
    async def get_artifacts(
        self,
        project_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get all artifacts for a project.
        
        Args:
            project_id: Project ID
        
        Returns:
            List of artifact dicts
        """
        operation_start_time = time.time()
        operation_context = {
            "operation": "get",
            "project_id": project_id
        }
        
        logger.info(
            f"[UNIFIED_ARTIFACT] 🚀 Starting artifact retrieval",
            extra={"operation_context": operation_context}
        )
        
        try:
            response = await get_project_artifacts(project_id)
            operation_duration = time.time() - operation_start_time
            
            if response.success and response.data:
                artifacts = response.data
                operation_context.update({
                    "duration_ms": int(operation_duration * 1000),
                    "status": "success",
                    "artifact_count": len(artifacts)
                })
                logger.info(
                    f"[UNIFIED_ARTIFACT] ✅ Retrieved {len(artifacts)} artifacts for project {project_id} "
                    f"(duration: {operation_duration:.3f}s)",
                    extra={"operation_context": operation_context}
                )
                return artifacts
            else:
                error_context = self._create_error_context(
                    operation="get",
                    project_id=project_id,
                    error_type="api_error"
                )
                logger.warning(
                    f"[UNIFIED_ARTIFACT] ⚠️ Failed to get artifacts",
                    extra={"error_context": error_context, "api_error": response.error}
                )
                return []
                
        except Exception as e:
            self._handle_error(
                error=e,
                operation="get",
                project_id=project_id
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

