"""
Project Fingerprint Convex API Integration

Complete toolkit with all 12 functions matching http.ts routes exactly.
Optimized for live fingerprint discovery during project conversations.
"""

from typing import Dict, Any, Optional, List
import logging
from .base import call_convex_api, format_api_response
from ..convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


# ============================================================================
# CORE FINGERPRINT OPERATIONS - Live Discovery
# ============================================================================

async def create_fingerprint(project_id: str, user_id: str, name: str, description: Optional[str] = None) -> Dict[str, Any]:
    """
    Create fingerprint when starting discovery process.
    
    Args:
        project_id: The ID of the project
        user_id: The ID of the user  
        name: Name for the fingerprint
        description: Optional description
        
    Returns:
        Dict containing success status and fingerprint_id
    """
    try:
        logger.info(f"[create_fingerprint] Creating fingerprint for project {project_id}")

        # Build args, excluding None values to match Convex optional fields
        args = {
            "projectId": project_id,
            "userId": user_id,
            "name": name,
        }
        
        # Only include description if it's not None (Convex expects optional fields to be omitted, not null)
        if description is not None:
            args["description"] = description

        result = await call_convex_api(
            path="api/project-fingerprint/create",
            method="POST",
            args=args
        )

        # Use the centralized response handler to unwrap the nested data properly
        wrapped_response = unwrap_convex_response(result, context="create_fingerprint")
        
        if wrapped_response.success:
            # Extract fingerprint_id from the properly unwrapped data
            data = wrapped_response.data
            fingerprint_id = None
            
            if isinstance(data, dict):
                fingerprint_id = data.get('fingerprintId') or data.get('_id')
            elif isinstance(data, str):
                fingerprint_id = data  # Sometimes the ID is returned directly
                
            return format_api_response(
                success=True,
                data={'fingerprint_id': fingerprint_id},
                error=None
            )
        else:
            return format_api_response(
                success=False,
                data=None,
                error=wrapped_response.error
            )

    except Exception as e:
        logger.error(f"[create_fingerprint] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to create fingerprint: {str(e)}")


async def get_fingerprint_by_project(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Get fingerprint by project ID - Primary access pattern.
    
    Args:
        project_id: The ID of the project
        
    Returns:
        The fingerprint data or None if not found
    """
    try:
        logger.info(f"[get_fingerprint_by_project] Fetching fingerprint for project {project_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/getByProject",
            method="POST",
            args={"projectId": project_id}
        )

        # Use the centralized response handler to unwrap the nested data properly
        wrapped_response = unwrap_convex_response(result, context="get_fingerprint_by_project")
        return wrapped_response.data if wrapped_response.success else None

    except Exception as e:
        logger.error(f"[get_fingerprint_by_project] Exception: {str(e)}")
        return None


async def get_full_context(project_id: str) -> Optional[Dict[str, Any]]:
    """
    Get full fingerprint context for AI agents.
    
    Args:
        project_id: The ID of the project
        
    Returns:
        Complete fingerprint data for AI processing
    """
    try:
        logger.info(f"[get_full_context] Fetching full context for project {project_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/getFullContext",
            method="POST",
            args={"projectId": project_id}
        )

        if result and result.get("success") and result.get("data"):
            return result["data"]
        return None

    except Exception as e:
        logger.error(f"[get_full_context] Exception: {str(e)}")
        return None


async def update_discovery_progress(
    project_id: str, 
    fields_update: Dict[str, Any], 
    trigger: str = "conversation",
    confidence_scores: Optional[Dict[str, float]] = None,
    conversation_message_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update discovery progress after each AI conversation turn.
    
    Args:
        project_id: The ID of the project
        fields_update: Dictionary of fields to update
        trigger: What triggered the update
        confidence_scores: Confidence scores for updated fields
        conversation_message_id: Related conversation message
        
    Returns:
        Dict containing success status and update details
    """
    try:
        logger.info(f"[update_discovery_progress] Updating progress for project {project_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/updateProgress",
            method="POST",
            args={
                "projectId": project_id,
                "fieldsUpdate": fields_update,
                "trigger": trigger,
                "confidence_scores": confidence_scores,
                "conversationMessageId": conversation_message_id
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[update_discovery_progress] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to update progress: {str(e)}")


async def complete_discovery(project_id: str, final_fields: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Mark discovery as complete.
    
    Args:
        project_id: The ID of the project
        final_fields: Any final field updates
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[complete_discovery] Completing discovery for project {project_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/complete",
            method="POST",
            args={
                "projectId": project_id,
                "finalFields": final_fields
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[complete_discovery] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to complete discovery: {str(e)}")


async def fingerprint_exists(project_id: str) -> bool:
    """
    Quick existence check.
    
    Args:
        project_id: The ID of the project
        
    Returns:
        True if fingerprint exists, False otherwise
    """
    try:
        logger.info(f"[fingerprint_exists] Checking existence for project {project_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/exists",
            method="POST",
            args={"projectId": project_id}
        )

        # Use the centralized response handler to unwrap the nested data properly
        wrapped_response = unwrap_convex_response(result, context="fingerprint_exists")
        
        if wrapped_response.success:
            data = wrapped_response.data
            if isinstance(data, dict):
                return data.get("exists", False)
            elif isinstance(data, bool):
                return data
            else:
                return False
        return False

    except Exception as e:
        logger.error(f"[fingerprint_exists] Exception: {str(e)}")
        return False


async def get_completion_status(project_id: str) -> Dict[str, Any]:
    """
    Get completion status for UI progress indicators.
    
    Args:
        project_id: The ID of the project
        
    Returns:
        Dict containing completion status information
    """
    try:
        logger.info(f"[get_completion_status] Getting status for project {project_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/getCompletionStatus",
            method="POST",
            args={"projectId": project_id}
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[get_completion_status] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to get status: {str(e)}")


# ============================================================================
# MANAGEMENT OPERATIONS
# ============================================================================

async def update_status(fingerprint_id: str, status: str, reason: Optional[str] = None) -> Dict[str, Any]:
    """
    Update fingerprint status (active, archived, etc.).
    
    Args:
        fingerprint_id: The ID of the fingerprint
        status: New status value
        reason: Optional reason for status change
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[update_status] Updating status for fingerprint {fingerprint_id} to {status}")

        result = await call_convex_api(
            path="api/project-fingerprint/updateStatus",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "status": status,
                "reason": reason
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[update_status] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to update status: {str(e)}")


async def delete_fingerprint(fingerprint_id: str, user_id: str) -> Dict[str, Any]:
    """
    Delete fingerprint and evolution history.
    
    Args:
        fingerprint_id: The ID of the fingerprint record
        user_id: The ID of the user for security
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[delete_fingerprint] Deleting fingerprint {fingerprint_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/delete",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[delete_fingerprint] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to delete fingerprint: {str(e)}")


async def get_evolution_history(fingerprint_id: str, limit: Optional[int] = 10) -> Dict[str, Any]:
    """
    Get evolution history for debugging/analysis.
    
    Args:
        fingerprint_id: The ID of the fingerprint
        limit: Maximum number of history entries
        
    Returns:
        Dict containing evolution history
    """
    try:
        logger.info(f"[get_evolution_history] Getting history for fingerprint {fingerprint_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/getEvolutionHistory",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "limit": limit
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[get_evolution_history] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to get history: {str(e)}")


async def get_by_user(user_id: str, limit: Optional[int] = 50) -> Dict[str, Any]:
    """
    Get user's fingerprints for dashboard.
    
    Args:
        user_id: The ID of the user
        limit: Maximum number of fingerprints
        
    Returns:
        Dict containing user's fingerprints
    """
    try:
        logger.info(f"[get_by_user] Getting fingerprints for user {user_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/getByUser",
            method="POST",
            args={
                "userId": user_id,
                "limit": limit
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[get_by_user] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to get user fingerprints: {str(e)}")


async def batch_update_fields(
    fingerprint_id: str, 
    field_updates: List[Dict[str, Any]], 
    trigger: str = "batch_processing"
) -> Dict[str, Any]:
    """
    Batch update multiple fields efficiently.
    
    Args:
        fingerprint_id: The ID of the fingerprint
        field_updates: List of field updates with field, value, confidence
        trigger: What triggered the batch update
        
    Returns:
        Dict containing success status and update details
    """
    try:
        logger.info(f"[batch_update_fields] Batch updating {len(field_updates)} fields for fingerprint {fingerprint_id}")

        result = await call_convex_api(
            path="api/project-fingerprint/batchUpdate",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "fieldUpdates": field_updates,
                "trigger": trigger
            }
        )

        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )

    except Exception as e:
        logger.error(f"[batch_update_fields] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to batch update: {str(e)}")
