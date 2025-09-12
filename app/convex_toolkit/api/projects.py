"""
Projects Convex API Integration

Handles all Convex operations for projects including creation, 
retrieval, updates, and deletion.
"""

from typing import Dict, Any, Optional
import logging
from .base import call_convex_api

logger = logging.getLogger(__name__)


async def update_project(
    project_id: str,
    user_id: str,
    updates: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Update a project in Convex.
    
    Args:
        project_id (str): The ID of the project
        user_id (str): The ID of the user
        updates (Dict[str, Any]): The updates to apply
        
    Returns:
        Dict[str, Any]: Success status or error
    """
    try:
        logger.info(f"[update_project] Updating project {project_id} for user {user_id}")
        
        # Prepare the data for Convex mutation
        convex_args = {
            "projectId": project_id,
            "userId": user_id,
            **updates
        }
        
        # Call the Convex mutation
        result = await call_convex_api(
            path="api/projects/updateProject",
            method="POST",
            args=convex_args
        )
        
        logger.info(f"[update_project] Convex response: {result}")
        
        if result and result.get("success"):
            return {
                "success": True,
                "data": result.get("data")
            }
        else:
            error_msg = result.get("error", "Unknown error from Convex") if result else "Empty response from Convex"
            logger.error(f"[update_project] Failed to update project: {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
            
    except Exception as e:
        logger.error(f"[update_project] Exception during project update: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


async def update_project_fingerprint_id(
    project_id: str,
    user_id: str,
    fingerprint_id: str
) -> Dict[str, Any]:
    """
    Update a project's fingerprint ID in Convex.
    
    Args:
        project_id (str): The ID of the project
        user_id (str): The ID of the user
        fingerprint_id (str): The ID of the fingerprint
        
    Returns:
        Dict[str, Any]: Success status or error
    """
    try:
        logger.info(f"[update_project_fingerprint_id] Updating project {project_id} with fingerprint {fingerprint_id}")
        
        # Call the Convex mutation
        result = await call_convex_api(
            path="api/projects/updateProjectFingerprintId",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id,
                "fingerprintId": fingerprint_id
            }
        )
        
        logger.info(f"[update_project_fingerprint_id] Convex response: {result}")
        
        # The result should be the project ID directly from the mutation
        if result:
            return {
                "success": True,
                "data": result
            }
        else:
            logger.error(f"[update_project_fingerprint_id] Empty response from Convex")
            return {
                "success": False,
                "error": "Empty response from Convex"
            }
            
    except Exception as e:
        logger.error(f"[update_project_fingerprint_id] Exception during project fingerprint ID update: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


async def get_projects_for_user(user_id: str) -> list:
    """
    Get all projects for a user from Convex.
    
    Args:
        user_id (str): The ID of the user
        
    Returns:
        list: List of user's projects
    """
    try:
        logger.info(f"[get_projects_for_user] Getting projects for user {user_id}")
        
        result = await call_convex_api(
            path="api/projects/getProjectsForUser",
            method="GET",
            args={"userId": user_id}
        )
        
        logger.info(f"[get_projects_for_user] Convex response: {result}")
        
        if result and result.get("success") and result.get("data"):
            projects = result["data"]
            logger.info(f"[get_projects_for_user] Found {len(projects)} projects")
            return projects
        else:
            error_msg = result.get("error", "Unknown error") if result else "Empty response from Convex"
            logger.error(f"[get_projects_for_user] Failed to get projects: {error_msg}")
            raise Exception(f"Failed to get projects: {error_msg}")
            
    except Exception as e:
        logger.error(f"[get_projects_for_user] Exception during projects retrieval: {str(e)}")
        raise Exception(f"Failed to get projects: {str(e)}")


