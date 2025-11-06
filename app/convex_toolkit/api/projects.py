"""
Projects Convex API Integration

Complete toolkit with all functions matching the new HTTP routes.
Optimized for project management and discovery workflows.
"""

from typing import Dict, Any, Optional, List
import logging
from .base import call_convex_api, format_api_response
from ..convex_response_handler import unwrap_convex_response, unwrap_convex_list, unwrap_convex_dict

logger = logging.getLogger(__name__)


# ============================================================================
# CORE PROJECT OPERATIONS
# ============================================================================

async def create_project(
    user_id: str, 
    name: str, 
    description: Optional[str] = None,
    note_ids: Optional[List[str]] = None,
    conversation_ids: Optional[List[str]] = None,
    cognitive_field_ids: Optional[List[str]] = None,
    shard_ids: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    ⚠️ DEPRECATED: Create a standalone project.
    
    WARNING: Projects should NEVER be created standalone!
    Use create_conversation() instead which atomically creates:
    - Project
    - Assignment Fingerprint
    - Conversation
    - ONE Cognitive Field
    
    This function is kept for backward compatibility only.
    Creating a project this way will result in an INCOMPLETE, BROKEN project
    without its required conversation, fingerprint, and cognitive field.
    
    Args:
        user_id: The user's ID
        name: Project name
        description: Optional project description
        note_ids: Optional list of note IDs to attach
        conversation_ids: Optional list of conversation IDs to attach
        cognitive_field_ids: Optional list of cognitive field IDs to attach
        shard_ids: Optional list of shard IDs to attach
        
    Returns:
        Dict containing success status and project_id
    """
    try:
        logger.warning(f"[create_project] ⚠️ DEPRECATED: Creating standalone project '{name}' - this will create an INCOMPLETE project!")
        logger.warning(f"[create_project] Use create_conversation() instead for atomic creation of all 4 entities")
        
        # Build args, excluding None values to match Convex optional fields
        args = {
            "userId": user_id,
            "name": name,
        }
        
        # Only include optional fields if they're not None (Convex expects optional fields to be omitted, not null)
        if description is not None:
            args["description"] = description
        if note_ids is not None and len(note_ids) > 0:
            args["noteIds"] = note_ids
        if conversation_ids is not None and len(conversation_ids) > 0:
            args["conversationIds"] = conversation_ids
        # Map cognitive_field_ids to crystalIds for Convex compatibility
        if cognitive_field_ids is not None and len(cognitive_field_ids) > 0:
            args["crystalIds"] = cognitive_field_ids
        if shard_ids is not None and len(shard_ids) > 0:
            args["shardIds"] = shard_ids

        result = await call_convex_api(
            path="api/projects/create",
            method="POST",
            args=args
        )
        
        # Use the centralized response handler to unwrap the nested data properly
        wrapped_response = unwrap_convex_response(result, context="create_project")
        
        if wrapped_response.success:
            # Extract project_id from the properly unwrapped data
            data = wrapped_response.data
            project_id = None
            
            if isinstance(data, dict):
                project_id = data.get('projectId') or data.get('_id')
            elif isinstance(data, str):
                project_id = data  # Sometimes the ID is returned directly
                
            logger.info(f"[create_project] Success: project_id={project_id}")
            return format_api_response(
                success=True,
                data={'project_id': project_id},
                error=None
            )
        else:
            return format_api_response(
                success=False,
                data=None,
                error=wrapped_response.error
            )
        
    except Exception as e:
        logger.error(f"[create_project] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to create project: {str(e)}")


async def get_project_by_id(project_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Get project by ID.
    
    Args:
        project_id: The project ID
        user_id: User ID for ownership validation (optional for backward compatibility)
        
    Returns:
        Project data or None if not found
    """
    try:
        logger.info(f"[get_project_by_id] Getting project {project_id}")
        
        # Validate required parameters
        if not project_id:
            logger.error("[get_project_by_id] project_id is required")
            return None
        
        # Build args with required parameters
        args = {"projectId": project_id}
        if user_id:
            args["userId"] = user_id
        else:
            logger.warning(f"[get_project_by_id] No user_id provided for project {project_id} - may fail validation")
        
        result = await call_convex_api(
            path="api/projects/getById",
            method="POST",
            args=args
        )
        
        # Use the centralized response handler to unwrap the nested data properly
        wrapped_response = unwrap_convex_response(result, context="get_project_by_id")
        return wrapped_response.data if wrapped_response.success else None
        
    except Exception as e:
        logger.error(f"[get_project_by_id] Exception: {str(e)}")
        return None


async def get_projects_by_user(user_id: str, limit: Optional[int] = 50) -> List[Dict[str, Any]]:
    """
    Get all projects for a user.
    
    Args:
        user_id: The user's ID
        limit: Maximum number of projects to return
        
    Returns:
        List of user's projects
    """
    try:
        logger.info(f"[get_projects_by_user] Getting projects for user {user_id}")
        
        result = await call_convex_api(
            path="api/projects/getByUser",
            method="POST",
            args={
                "userId": user_id,
                "limit": limit
            }
        )
        
        # Use the centralized response handler to unwrap the nested data properly
        projects = unwrap_convex_list(result, context="get_projects_by_user")
        logger.info(f"[get_projects_by_user] Found {len(projects)} projects")
        return projects
        
    except Exception as e:
        logger.error(f"[get_projects_by_user] Exception: {str(e)}")
        return []


async def project_exists(project_id: str, user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Check if project exists and user has access.
    
    Args:
        project_id: The project ID
        user_id: Optional user ID for access check
        
    Returns:
        Dict with exists, hasAccess, and name if available
    """
    try:
        logger.info(f"[project_exists] Checking project {project_id}")
        
        result = await call_convex_api(
            path="api/projects/exists",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id
            }
        )
        
        if result and result.get("success") and result.get("data"):
            return result["data"]
        return {"exists": False}
        
    except Exception as e:
        logger.error(f"[project_exists] Exception: {str(e)}")
        return {"exists": False}


async def get_recent_projects(user_id: str, limit: Optional[int] = 10) -> List[Dict[str, Any]]:
    """
    Get recent projects for quick access.
    
    Args:
        user_id: The user's ID
        limit: Maximum number of projects to return
        
    Returns:
        List of recent projects
    """
    try:
        logger.info(f"[get_recent_projects] Getting recent projects for user {user_id}")
        
        result = await call_convex_api(
            path="api/projects/getRecent",
            method="POST",
            args={
                "userId": user_id,
                "limit": limit
            }
        )
        
        if result and result.get("success") and result.get("data"):
            return result["data"]
        return []
        
    except Exception as e:
        logger.error(f"[get_recent_projects] Exception: {str(e)}")
        return []


# ============================================================================
# PROJECT CONTENT MANAGEMENT
# ============================================================================

async def add_content_to_project(
    project_id: str,
    user_id: str,
    content_type: str,
    content_id: str
) -> Dict[str, Any]:
    """
    Add content to project.
    
    Args:
        project_id: The project ID
        user_id: The user's ID
        content_type: Type of content (note, conversation, cognitive_field, shard, analysis)
        content_id: The content ID
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[add_content_to_project] Adding {content_type} {content_id} to project {project_id}")
        
        result = await call_convex_api(
            path="api/projects/addContent",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id,
                "contentType": content_type,
                "contentId": content_id
            }
        )
        
        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )
        
    except Exception as e:
        logger.error(f"[add_content_to_project] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to add content: {str(e)}")


# ============================================================================
# PROJECT INTELLIGENCE MANAGEMENT
# ============================================================================

async def link_fingerprint_to_project(
    project_id: str,
    user_id: str,
    fingerprint_id: str
) -> Dict[str, Any]:
    """
    Link fingerprint to project.
    
    Args:
        project_id: The project ID
        user_id: The user's ID
        fingerprint_id: The fingerprint ID
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[link_fingerprint_to_project] Linking fingerprint {fingerprint_id} to project {project_id}")
        
        result = await call_convex_api(
            path="api/projects/linkFingerprint",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id,
                "fingerprintId": fingerprint_id
            }
        )
        
        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )
        
    except Exception as e:
        logger.error(f"[link_fingerprint_to_project] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to link fingerprint: {str(e)}")


# ============================================================================
# PROJECT MANAGEMENT
# ============================================================================

async def update_project(
    project_id: str,
    user_id: str,
    updates: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Update project basic info.
    
    Args:
        project_id: The project ID
        user_id: The user's ID
        updates: Dict with name and/or description
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[update_project] Updating project {project_id}")
        
        result = await call_convex_api(
            path="api/projects/updateProject",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id,
                "updates": updates
            }
        )
        
        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )
        
    except Exception as e:
        logger.error(f"[update_project] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to update project: {str(e)}")


async def delete_project(project_id: str, user_id: str) -> Dict[str, Any]:
    """
    Delete project and cleanup.
    
    Args:
        project_id: The project ID
        user_id: The user's ID for security
        
    Returns:
        Dict containing success status
    """
    try:
        logger.info(f"[delete_project] Deleting project {project_id}")
        
        result = await call_convex_api(
            path="api/projects/delete",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id
            }
        )
        
        return format_api_response(
            success=result.get('success', False),
            data=result.get('data'),
            error=result.get('error') if not result.get('success') else None
        )
        
    except Exception as e:
        logger.error(f"[delete_project] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to delete project: {str(e)}")


# ============================================================================
# CONVENIENCE FUNCTIONS FOR PROJECT DISCOVERY
# ============================================================================

async def get_or_create_project_for_discovery(
    user_id: str,
    project_name: str,
    project_description: Optional[str] = None,
    note_ids: Optional[List[str]] = None,
    conversation_ids: Optional[List[str]] = None,
    cognitive_field_ids: Optional[List[str]] = None,
    shard_ids: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Get existing project or create new one for discovery.
    Optimized for the project discovery workflow.
    
    Args:
        user_id: The user's ID
        project_name: Name of the project
        project_description: Optional description
        note_ids: Optional list of note IDs to attach
        conversation_ids: Optional list of conversation IDs to attach
        cognitive_field_ids: Optional list of cognitive field IDs to attach
        shard_ids: Optional list of shard IDs to attach
        
    Returns:
        Dict with success status and project data
    """
    try:
        logger.info(f"[get_or_create_project_for_discovery] Getting/creating project '{project_name}' for user {user_id}")
        
        # Log attached items if provided
        if note_ids or conversation_ids or cognitive_field_ids or shard_ids:
            logger.info(f"[get_or_create_project_for_discovery] Attaching items: notes={len(note_ids or [])}, convs={len(conversation_ids or [])}, fields={len(cognitive_field_ids or [])}, shards={len(shard_ids or [])}")
        
        # First, try to find existing project by name
        user_projects = await get_projects_by_user(user_id, limit=100)
        logger.info(f"[get_or_create_project_for_discovery] Retrieved {len(user_projects)} projects, type: {type(user_projects)}")
        
        # Look for exact name match
        existing_project = None
        if user_projects and isinstance(user_projects, list):
            for project in user_projects:
                if isinstance(project, dict) and project.get('name', '').lower() == project_name.lower():
                    existing_project = project
                    break
        else:
            logger.warning(f"[get_or_create_project_for_discovery] user_projects is not a list: {type(user_projects)}")
        
        if existing_project:
            logger.info(f"[get_or_create_project_for_discovery] Found existing project: {existing_project['_id']}")
            return format_api_response(
                success=True,
                data={
                    'project_id': existing_project['_id'],
                    'project': existing_project,
                    'created': False
                }
            )
        
        # Create new project with attached items
        logger.info(f"[get_or_create_project_for_discovery] Creating new project with attached items")
        create_result = await create_project(
            user_id=user_id,
            name=project_name,
            description=project_description,
            note_ids=note_ids,
            conversation_ids=conversation_ids,
            cognitive_field_ids=cognitive_field_ids,
            shard_ids=shard_ids
        )
        
        if create_result.get('success'):
            project_id = create_result['data']['project_id']
            
            # Get the full project data
            project_data = await get_project_by_id(project_id, user_id)
            
            return format_api_response(
                success=True,
                data={
                    'project_id': project_id,
                    'project': project_data,
                    'created': True
                }
            )
        else:
            return create_result
        
    except Exception as e:
        logger.error(f"[get_or_create_project_for_discovery] Exception: {str(e)}")
        return format_api_response(success=False, error=f"Failed to get/create project: {str(e)}")


async def ensure_project_has_fingerprint(
    project_id: str,
    user_id: str
) -> Optional[str]:
    """
    Ensure project has a linked fingerprint, return fingerprint ID.
    
    Args:
        project_id: The project ID
        user_id: The user's ID
        
    Returns:
        Fingerprint ID if exists/created, None if failed
    """
    try:
        logger.info(f"[ensure_project_has_fingerprint] Checking fingerprint for project {project_id}")
        
        # Get project to check if it already has fingerprint
        project = await get_project_by_id(project_id, user_id)
        
        if not project:
            logger.error(f"[ensure_project_has_fingerprint] Project not found: {project_id}")
            return None
        
        # If project already has fingerprint, return it
        if project.get('fingerprintId'):
            logger.info(f"[ensure_project_has_fingerprint] Project already has fingerprint: {project['fingerprintId']}")
            return project['fingerprintId']
        
        # Need to create fingerprint - this would typically be done by the fingerprint toolkit
        # For now, just return None to indicate no fingerprint exists yet
        logger.info(f"[ensure_project_has_fingerprint] Project has no fingerprint yet")
        return None
        
    except Exception as e:
        logger.error(f"[ensure_project_has_fingerprint] Exception: {str(e)}")
        return None


# ============================================================================
# LEGACY COMPATIBILITY (to be removed after migration)
# ============================================================================

async def get_projects_for_user(user_id: str) -> List[Dict[str, Any]]:
    """
    Legacy function - use get_projects_by_user instead.
    """
    logger.warning("[get_projects_for_user] Using legacy function, migrate to get_projects_by_user")
    return await get_projects_by_user(user_id)


async def update_project_fingerprint_id(
    project_id: str,
    user_id: str,
    fingerprint_id: str
) -> Dict[str, Any]:
    """
    Legacy function - use link_fingerprint_to_project instead.
    """
    logger.warning("[update_project_fingerprint_id] Using legacy function, migrate to link_fingerprint_to_project")
    return await link_fingerprint_to_project(project_id, user_id, fingerprint_id)