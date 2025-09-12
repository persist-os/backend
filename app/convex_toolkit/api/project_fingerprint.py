"""
Project Fingerprint Convex API Integration

Handles all Convex operations for project fingerprints including creation, 
retrieval, updates, and deletion.
"""

from typing import Dict, Any, Optional
import logging
from .base import call_convex_api

logger = logging.getLogger(__name__)


async def get_fingerprint(fingerprint_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """
    Get project fingerprint by ID from Convex.
    
    Args:
        fingerprint_id: The ID of the fingerprint
        user_id: The ID of the user
        
    Returns:
        The fingerprint data or None if not found
    """
    try:
        logger.info(f"[get_fingerprint] Fetching fingerprint {fingerprint_id} for user {user_id}")

        # Call the Convex query
        result = await call_convex_api(
            path="api/project-fingerprint/getFingerprint",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id
            }
        )

        logger.info(f"[get_fingerprint] Convex response: {result}")
        
        # Extract the actual data from the formatted response
        if result and result.get("success") and result.get("data"):
            return result["data"]
        else:
            logger.warning(f"[get_fingerprint] No fingerprint found for ID: {fingerprint_id}")
            return None

    except Exception as e:
        logger.error(f"[get_fingerprint] Exception during fingerprint fetch: {str(e)}")
        raise Exception(f"Failed to fetch fingerprint: {str(e)}")


async def get_fingerprint_by_project(project_id: str, user_id: str) -> Optional[Dict[str, Any]]:
    """
    Get project fingerprint by project ID from Convex.
    
    Args:
        project_id: The ID of the project
        user_id: The ID of the user
        
    Returns:
        The fingerprint data or None if not found
    """
    try:
        logger.info(f"[get_fingerprint_by_project] Fetching fingerprint for project {project_id}")

        # Call the Convex query
        result = await call_convex_api(
            path="api/project-fingerprint/getFingerprintByProject",
            method="POST",
            args={
                "projectId": project_id,
                "userId": user_id
            }
        )

        logger.info(f"[get_fingerprint_by_project] Convex response: {result is not None}")
        return result

    except Exception as e:
        logger.error(f"[get_fingerprint_by_project] Exception during fingerprint fetch: {str(e)}")
        raise Exception(f"Failed to fetch fingerprint by project: {str(e)}")


async def create_fingerprint(fingerprint_data: Dict[str, Any]) -> str:
    """
    Create a new project fingerprint in Convex.
    
    Args:
        fingerprint_data: The fingerprint data to store
        
    Returns:
        The ID of the created fingerprint record
    """
    try:
        logger.info(f"[create_fingerprint] Creating fingerprint for project {fingerprint_data.get('projectId')}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-fingerprint/createFingerprint",
            method="POST",
            args=fingerprint_data
        )

        logger.info(f"[create_fingerprint] Convex response: {result}")

        # The result should be the fingerprint ID directly from the mutation
        if result:
            return result
        else:
            logger.error(f"[create_fingerprint] Empty response from Convex")
            raise Exception("Empty response from Convex")

    except Exception as e:
        logger.error(f"[create_fingerprint] Exception during fingerprint creation: {str(e)}")
        raise Exception(f"Failed to create fingerprint: {str(e)}")


async def update_fingerprint(fingerprint_id: str, user_id: str, updates: Dict[str, Any]) -> bool:
    """
    Update project fingerprint in Convex.
    
    Args:
        fingerprint_id: The ID of the fingerprint record
        user_id: The ID of the user
        updates: The updates to apply
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[update_fingerprint] Updating fingerprint {fingerprint_id}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-fingerprint/updateFingerprint",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id,
                "updates": updates
            }
        )

        logger.info(f"[update_fingerprint] Convex response: {result}")
        return bool(result)

    except Exception as e:
        logger.error(f"[update_fingerprint] Exception during fingerprint update: {str(e)}")
        raise Exception(f"Failed to update fingerprint: {str(e)}")


async def delete_fingerprint(fingerprint_id: str, user_id: str) -> bool:
    """
    Delete project fingerprint from Convex.
    
    Args:
        fingerprint_id: The ID of the fingerprint record
        user_id: The ID of the user
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info(f"[delete_fingerprint] Deleting fingerprint {fingerprint_id}")

        # Call the Convex mutation
        result = await call_convex_api(
            path="api/project-fingerprint/deleteFingerprint",
            method="POST",
            args={
                "fingerprintId": fingerprint_id,
                "userId": user_id
            }
        )

        logger.info(f"[delete_fingerprint] Convex response: {result}")
        return bool(result)

    except Exception as e:
        logger.error(f"[delete_fingerprint] Exception during fingerprint deletion: {str(e)}")
        raise Exception(f"Failed to delete fingerprint: {str(e)}")
