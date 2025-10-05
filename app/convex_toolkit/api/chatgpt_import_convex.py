"""
ChatGPT Import Convex API - Track one-time import status.
"""

from typing import Dict, Any, Optional
from app.convex_toolkit.api.base import call_convex_api


async def check_has_imported(user_id: str) -> Dict[str, Any]:
    """
    Check if user has already imported ChatGPT data.
    
    Returns:
        {
            "hasImported": bool,
            "lastAttempt": Optional[int],
            "attempts": int,
            "contentProcessed": Optional[dict]
        }
    """
    return await call_convex_api(
        path="api/chatgptImport/checkHasImported",
        method="POST",
        args={"userId": user_id},
        timeout=5
    )


async def mark_import_complete(
    user_id: str,
    content_processed: Optional[Dict[str, int]] = None
) -> Dict[str, Any]:
    """
    Mark ChatGPT import as completed for user.
    
    Args:
        user_id: User ID
        content_processed: Stats about imported content
            {
                "conversations": int,
                "totalItems": int,
                "messages": int
            }
    
    Returns:
        {"success": bool}
    """
    return await call_convex_api(
        path="api/chatgptImport/markImportComplete",
        method="POST",
        args={
            "userId": user_id,
            "contentProcessed": content_processed
        },
        timeout=5
    )


async def record_import_attempt(user_id: str) -> Dict[str, Any]:
    """
    Record an import attempt (for tracking failures).
    
    Returns:
        {"success": bool}
    """
    return await call_convex_api(
        path="api/chatgptImport/recordImportAttempt",
        method="POST",
        args={"userId": user_id},
        timeout=5
    )


async def update_import_status(
    user_id: str,
    job_id: Optional[str] = None,
    status: str = "queued",
    progress: Optional[str] = None,
    error: Optional[str] = None,
    progress_details: Optional[Dict[str, Any]] = None,
    content_processed: Optional[Dict[str, int]] = None
) -> Dict[str, Any]:
    """
    Update ChatGPT import status in Convex (for reactive frontend).
    Frontend watches this table and updates UI automatically.
    
    Note: Related jobs are now tracked by directly querying background_jobs table
    by type (chatgpt_import, shard_extraction, crystal_formation).
    
    Args:
        user_id: User ID
        job_id: Background job ID
        status: "queued", "running", "processing", "completed", "failed"
        progress: Human-readable progress message
        error: Error message if failed
        progress_details: Detailed progress tracking
            {
                "totalConversations": int,
                "processedConversations": int,
                "totalBatches": int,
                "processedBatches": int,
                "totalMessages": int,
                "processedMessages": int,
                "percentComplete": float (0-100),
                "currentBatch": int,
                "processingPhase": str
            }
        content_processed: Stats about imported content
            {
                "conversations": int,
                "totalItems": int,
                "messages": int
            }
    
    Returns:
        {"success": bool}
    """
    # Build args dict, excluding None values for optional fields
    args = {
        "userId": user_id,
        "status": status,
    }
    
    # Only include optional fields if they have values
    if job_id is not None:
        args["jobId"] = job_id
    if progress is not None:
        args["progress"] = progress
    if error is not None:
        args["error"] = error
    if progress_details is not None:
        args["progressDetails"] = progress_details
    if content_processed is not None:
        args["contentProcessed"] = content_processed
    
    return await call_convex_api(
        path="api/chatgptImport/updateImportStatus",
        method="POST",
        args=args,
        timeout=10
    )


async def get_import_status(user_id: str) -> Dict[str, Any]:
    """
    Get ChatGPT import status for user (for checking current state).
    
    Note: This only returns the main import tracking data. For related jobs,
    frontend queries background_jobs table directly via getImportRelatedJobs.
    
    Args:
        user_id: User ID
    
    Returns:
        {
            "jobId": str,
            "status": str,
            "progress": str,
            "progressDetails": dict,
            "hasImported": bool,
            "completedAt": int,
            "contentProcessed": dict
        }
    """
    return await call_convex_api(
        path="api/chatgptImport/getImportStatus",
        method="POST",
        args={"userId": user_id},
        timeout=5
    )

