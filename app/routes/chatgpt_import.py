"""
ChatGPT Import Routes - Upload and process ChatGPT conversation exports.

Endpoints:
- POST /api/v1/chatgpt/upload - Upload conversations.json.zip
- GET /api/v1/chatgpt/import/{job_id}/status - Check import status
"""

from fastapi import APIRouter, UploadFile, HTTPException, Request, File
from typing import Optional
from pydantic import BaseModel
import os
import time
import logging

from app.auth.auth_service import auth_service
from app.background_jobs.job_triggers import trigger_chatgpt_import
from app.background_jobs.types.job_types import JobPriority, JobType
from app.convex_toolkit.api.background_jobs_convex import get_user_jobs
from app.convex_toolkit.api.chatgpt_import_convex import check_has_imported, record_import_attempt
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.services.file_service import file_service
from app.services.signed_url_service import get_signed_url_service
from app.utility.log_sanitizer import sanitize_user_id_for_log
from fastapi import status as http_status

router = APIRouter()
logger = logging.getLogger(__name__)

# Log router initialization
logger.info("=" * 60)
logger.info("[CHATGPT_IMPORT] ChatGPT Import Router Initialized")
logger.info("[CHATGPT_IMPORT] Available endpoints:")
logger.info("[CHATGPT_IMPORT]   - POST /api/v1/chatgpt/upload-url")
logger.info("[CHATGPT_IMPORT]   - POST /api/v1/chatgpt/confirm-upload")
logger.info("[CHATGPT_IMPORT]   - POST /api/v1/chatgpt/upload")
logger.info("[CHATGPT_IMPORT]   - GET  /api/v1/chatgpt/import/{job_id}/status")
logger.info("=" * 60)

# Configuration
MAX_FILE_SIZE_MB = 100
GCS_CHATGPT_PREFIX = "chatgpt_imports"  # GCS folder for imports


# Request/Response Models
class ConfirmUploadRequest(BaseModel):
    """Request body for confirming a GCS upload."""
    file_path: str
    filename: str


@router.post("/api/v1/chatgpt/upload-url")
async def get_upload_url(http_request: Request):
    """
    Generate a signed URL for direct GCS upload (bypasses backend size limits).
    
    This endpoint returns a signed URL that the client can use to upload
    large files directly to GCS, bypassing the 32MB load balancer limit.
    
    Flow:
    1. Client calls this endpoint to get signed URL
    2. Client uploads file directly to GCS using PUT request
    3. Client calls /api/v1/chatgpt/confirm-upload to trigger processing
    
    Returns:
        {
            "upload_url": str,   # Use this URL for PUT request
            "gcs_url": str,      # Final GCS location
            "file_path": str,    # GCS path for confirmation
            "expires_in": int    # Seconds until URL expires
        }
    """
    logger.info(f"[CHATGPT_UPLOAD_URL] ===== ENDPOINT HIT =====")
    logger.info(f"[CHATGPT_UPLOAD_URL] Request path: {http_request.url.path}")
    logger.info(f"[CHATGPT_UPLOAD_URL] Request method: {http_request.method}")
    
    try:
        # 1. Authenticate user
        logger.info(f"[CHATGPT_UPLOAD_URL] Step 1: Authenticating user...")
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ User authenticated (user_hash: {user_hash})")
        
        # 2. Check if user has already imported
        logger.info(f"[CHATGPT_UPLOAD_URL] Step 2: Checking if user has already imported...")
        import_check_response = await check_has_imported(user_id)
        import_check = unwrap_convex_response(import_check_response, context="check_has_imported")
        
        if import_check.success and import_check.data.get("hasImported"):
            logger.warning(f"[CHATGPT_UPLOAD_URL] ⚠️ User has already imported (user_hash: {user_hash})")
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="You have already imported your ChatGPT data. Each user can only import once."
            )
        
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ User has not imported yet, proceeding...")
        
        # 3. Generate unique file path
        timestamp = int(time.time() * 1000)
        file_path = f"{GCS_CHATGPT_PREFIX}/{user_id}/{timestamp}_conversations.zip"
        logger.info(f"[CHATGPT_UPLOAD_URL] Step 3: Generated file path: {file_path}")
        
        # 4. Generate signed URL
        logger.info(f"[CHATGPT_UPLOAD_URL] Step 4: Generating signed URL...")
        signed_url_service = get_signed_url_service()
        url_data = signed_url_service.generate_upload_url(
            file_path=file_path,
            content_type='application/zip',
            expiration_minutes=30,
            max_size_bytes=MAX_FILE_SIZE_MB * 1024 * 1024  # 100MB
        )
        
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ Successfully generated signed URL (user_hash: {user_hash})")
        logger.info(f"[CHATGPT_UPLOAD_URL] URL expires in 30 minutes")
        
        # Return only the fields the frontend expects (upload_url, file_path)
        response_data = {
            "upload_url": url_data["upload_url"],
            "file_path": url_data["file_path"]
        }
        
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ Returning response: {response_data}")
        
        return response_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_UPLOAD_URL] Failed to generate upload URL: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate upload URL: {str(e)}"
        )


@router.post("/api/v1/chatgpt/confirm-upload")
async def confirm_upload(
    request_data: ConfirmUploadRequest,
    http_request: Request
):
    """
    Confirm that a file was uploaded to GCS and trigger processing.
    
    Call this after successfully uploading to the signed URL.
    
    Request Body:
        {
            "file_path": str,  # The GCS path from get_upload_url response
            "filename": str    # Original filename (e.g., "conversations.json.zip")
        }
    
    Returns:
        {
            "success": bool,
            "import_id": str,
            "status": "queued",
            "message": str,
            "file_size_mb": float
        }
    """
    logger.info(f"[CHATGPT_CONFIRM] ===== CONFIRMATION ENDPOINT HIT =====")
    logger.info(f"[CHATGPT_CONFIRM] File path: {request_data.file_path}")
    logger.info(f"[CHATGPT_CONFIRM] Filename: {request_data.filename}")
    
    file_path = request_data.file_path
    filename = request_data.filename
    
    try:
        # 1. Authenticate user
        logger.info(f"[CHATGPT_CONFIRM] Step 1: Authenticating user...")
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        logger.info(f"[CHATGPT_CONFIRM] ✓ User authenticated: {user_id}")
        
        # 2. Verify file exists in GCS
        logger.info(f"[CHATGPT_CONFIRM] Step 2: Verifying file exists in GCS...")
        signed_url_service = get_signed_url_service()
        verification = signed_url_service.verify_upload(file_path)
        
        if not verification['exists']:
            logger.error(f"[CHATGPT_CONFIRM] ❌ File not found: {file_path}")
            raise HTTPException(
                status_code=404,
                detail="File not found in GCS. Please upload the file first."
            )
        
        file_size_mb = verification['size'] / (1024 * 1024)
        logger.info(f"[CHATGPT_CONFIRM] ✓ File verified: {file_size_mb:.2f}MB")
        
        if file_size_mb > MAX_FILE_SIZE_MB:
            logger.error(f"[CHATGPT_CONFIRM] ❌ File too large: {file_size_mb:.1f}MB (max: {MAX_FILE_SIZE_MB}MB)")
            raise HTTPException(
                status_code=400,
                detail=f"File too large ({file_size_mb:.1f}MB). Maximum: {MAX_FILE_SIZE_MB}MB"
            )
        
        # 3. Record import attempt
        logger.info(f"[CHATGPT_CONFIRM] Step 3: Recording import attempt...")
        await record_import_attempt(user_id)
        logger.info(f"[CHATGPT_CONFIRM] ✓ Import attempt recorded")
        
        # 4. Trigger import job
        logger.info(f"[CHATGPT_CONFIRM] Step 4: Triggering import job...")
        gcs_url = verification['gcs_url']
        logger.info(f"[CHATGPT_CONFIRM] GCS URL: {gcs_url}")
        
        job_id = await trigger_chatgpt_import(
            user_id=user_id,
            gcs_url=gcs_url,
            filename=filename,
            file_size_mb=file_size_mb,
            priority=JobPriority.NORMAL
        )
        
        if not job_id:
            logger.error(f"[CHATGPT_CONFIRM] ❌ Failed to create import job")
            raise HTTPException(
                status_code=500,
                detail="Failed to create import job"
            )
        
        logger.info(f"[CHATGPT_CONFIRM] ✓ Successfully queued import job")
        logger.info(f"[CHATGPT_CONFIRM] Job ID: {job_id}")
        logger.info(f"[CHATGPT_CONFIRM] User: {user_id}")
        
        return {
            "success": True,
            "import_id": job_id,
            "status": "queued",
            "message": "Import queued for processing. Check status with import_id.",
            "file_size_mb": round(file_size_mb, 2)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_CONFIRM] Confirmation failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Upload confirmation failed: {str(e)}"
        )


@router.post("/api/v1/chatgpt/upload")
async def upload_chatgpt_export(
    file: UploadFile = File(...),
    http_request: Request = None
):
    """
    Upload ChatGPT conversations.json.zip file.
    
    Returns immediately with job_id for status checking.
    Processing happens in background via Redis job queue.
    
    Args:
        file: Uploaded .zip file containing conversations.json
    
    Returns:
        {
            "import_id": str,  # Job ID for status checking
            "status": "queued",
            "message": str
        }
    """
    try:
        # 1. Authenticate user
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CHATGPT_UPLOAD] Uploading file (user_hash: {user_hash}, filename: {file.filename})")
        
        # 2. Check if user has already imported (one-time import only)
        import_check_response = await check_has_imported(user_id)
        import_check = unwrap_convex_response(import_check_response, context="check_has_imported")
        
        if import_check.success and import_check.data.get("hasImported"):
            logger.warning(f"[CHATGPT_UPLOAD] User has already imported ChatGPT data (user_hash: {user_hash})")
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="You have already imported your ChatGPT data. Each user can only import once."
            )
        
        # 3. Validate file
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file provided")
        
        if not file.filename.endswith('.zip'):
            raise HTTPException(
                status_code=400,
                detail="File must be a .zip file (conversations.json.zip)"
            )
        
        # 4. Check file size
        # Read file content to check size
        file_content = await file.read()
        file_size_mb = len(file_content) / (1024 * 1024)
        
        if file_size_mb > MAX_FILE_SIZE_MB:
            raise HTTPException(
                status_code=400,
                detail=f"File too large ({file_size_mb:.1f}MB). Maximum: {MAX_FILE_SIZE_MB}MB"
            )
        
        logger.info(f"[CHATGPT_UPLOAD] File size: {file_size_mb:.2f}MB")
        
        # 5. Record import attempt
        await record_import_attempt(user_id)
        
        # 6. Upload file to Google Cloud Storage
        # This is production-ready: files persist across Cloud Run instances
        timestamp = int(time.time() * 1000)
        gcs_path = f"{GCS_CHATGPT_PREFIX}/{user_id}/{timestamp}_{file.filename}"
        
        try:
            gcs_url = file_service.upload_file(
                file_path=gcs_path,
                content=file_content,
                content_type='application/zip'
            )
            logger.info(f"[CHATGPT_UPLOAD] Uploaded file to GCS: {gcs_url}")
        except Exception as e:
            logger.error(f"[CHATGPT_UPLOAD] Failed to upload to GCS: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to upload file to storage: {str(e)}"
            )
        
        # 7. Trigger import job (atomic: Convex record -> Redis enqueue)
        # Pass GCS URL instead of file path - worker will download from GCS
        job_id = await trigger_chatgpt_import(
            user_id=user_id,
            gcs_url=gcs_url,
            filename=file.filename,
            file_size_mb=file_size_mb,
            priority=JobPriority.NORMAL
        )
        
        if not job_id:
            # Clean up GCS file if job creation failed
            try:
                file_service.delete_file(gcs_url)
            except Exception as cleanup_error:
                logger.warning(f"[CHATGPT_UPLOAD] Failed to cleanup GCS file: {cleanup_error}")
            
            raise HTTPException(
                status_code=500,
                detail="Failed to create import job"
            )
        
        logger.info(
            f"[CHATGPT_UPLOAD] Successfully queued ChatGPT import for user {user_id}, "
            f"job_id: {job_id}"
        )
        
        # 6. Return immediately (non-blocking!)
        return {
            "success": True,
            "import_id": job_id,
            "status": "queued",
            "message": "Import queued for processing. Check status with import_id.",
            "file_size_mb": round(file_size_mb, 2)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_UPLOAD] Upload failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Upload failed: {str(e)}"
        )


@router.get("/api/v1/chatgpt/import/{job_id}/status")
async def get_import_status(
    job_id: str,
    http_request: Request
):
    """
    Get status of ChatGPT import job.
    
    Polls the existing background_jobs table.
    
    Args:
        job_id: Job ID returned from upload endpoint
    
    Returns:
        {
            "job_id": str,
            "status": "queued" | "running" | "completed" | "failed",
            "result": dict (if completed),
            "error": str (if failed),
            "progress": str (human-readable)
        }
    """
    try:
        # Authenticate user
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # Get user's jobs and find this one
        # (There's no get_job_by_id function, so we use get_user_jobs with type filter)
        from app.background_jobs.types.job_types import JobType
        from app.convex_toolkit.convex_response_handler import unwrap_convex_response
        
        jobs_response = await get_user_jobs(
            user_id=user_id,
            job_type=JobType.CHATGPT_IMPORT.value,
            limit=100  # Get enough jobs to find the one we want
        )
        
        # Unwrap response
        response = unwrap_convex_response(jobs_response, context="get_user_jobs")
        
        if not response.success:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch jobs: {response.error or response.message}"
            )
        
        jobs = response.data or []
        
        # Find the specific job
        job = None
        for j in jobs:
            if j.get("jobId") == job_id or j.get("_id") == job_id:
                job = j
                break
        
        if not job:
            raise HTTPException(
                status_code=404,
                detail=f"Job {job_id} not found"
            )
        
        # Build response
        status = job.get("status", "unknown")
        result = job.get("result")
        error = job.get("error")
        
        # Create human-readable progress message
        progress = _format_progress_message(status, result, error)
        
        return {
            "success": True,
            "job_id": job_id,
            "status": status,
            "result": result,
            "error": error,
            "progress": progress,
            "created_at": job.get("createdAt"),
            "started_at": job.get("startedAt"),
            "completed_at": job.get("completedAt")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_STATUS] Status check failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Status check failed: {str(e)}"
        )


def _format_progress_message(status: str, result: Optional[dict], error: Optional[str]) -> str:
    """Format human-readable progress message."""
    if status == "queued":
        return "Import queued, waiting for processing..."
    
    elif status == "running":
        return "Processing conversations..."
    
    elif status == "completed":
        if result:
            convs = result.get("conversations_imported", 0)
            total = result.get("total_conversations", 0)
            messages = result.get("total_messages", 0)
            return f"✓ Imported {convs}/{total} conversations ({messages} messages)"
        return "✓ Import completed"
    
    elif status == "failed":
        if error:
            return f"✗ Import failed: {error}"
        return "✗ Import failed"
    
    else:
        return f"Status: {status}"


@router.get("/api/v1/chatgpt/check-imported")
async def check_has_imported_endpoint(http_request: Request):
    """
    Check if user has already imported ChatGPT data (one-time import).
    
    Returns:
        {"hasImported": bool, "attempts": int, "lastAttempt": Optional[int]}
    """
    try:
        # Authenticate user
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # Check import status
        check_response = await check_has_imported(user_id)
        check_result = unwrap_convex_response(check_response, context="check_has_imported")
        
        if not check_result.success:
            raise HTTPException(
                status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to check import status: {check_result.error or check_result.message}"
            )
        
        return check_result.data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_CHECK] Failed to check import status: {e}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to check import status: {str(e)}"
        )


@router.get("/api/v1/chatgpt/imports/active")
async def get_active_imports(http_request: Request):
    """
    Get user's active ChatGPT import jobs (queued or running).
    
    Returns:
        List[ImportStatusResponse]: List of active imports
    """
    try:
        # Authenticate user
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # Get user's chatgpt_import jobs that are active
        jobs_response = await get_user_jobs(
            user_id=user_id,
            job_type=JobType.CHATGPT_IMPORT.value,
            limit=10
        )
        
        # Unwrap response
        response = unwrap_convex_response(jobs_response, context="get_user_jobs")
        
        if not response.success:
            raise HTTPException(
                status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to fetch jobs: {response.error or response.message}"
            )
        
        jobs = response.data or []
        
        # Filter for active imports (queued or running)
        active_imports = []
        for job in jobs:
            status = job.get("status")
            if status in ["queued", "running"]:
                job_id = job.get("jobId") or job.get("_id")
                active_imports.append({
                    "success": True,
                    "job_id": job_id,
                    "status": status,
                    "result": job.get("result"),
                    "error": job.get("error"),
                    "progress": _format_progress_message(status, job.get("result"), job.get("error")),
                    "created_at": job.get("createdAt"),
                    "started_at": job.get("startedAt"),
                    "completed_at": job.get("completedAt")
                })
        
        return active_imports
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_ACTIVE] Failed to get active imports: {e}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get active imports: {str(e)}"
        )


@router.post("/api/v1/chatgpt/import/{job_id}/cancel")
async def cancel_import(job_id: str, http_request: Request):
    """
    Cancel a ChatGPT import job.
    
    Args:
        job_id: Job ID to cancel
    
    Returns:
        dict: Success response
    """
    try:
        # Authenticate user
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CHATGPT_CANCEL] Cancelling job (user_hash: {user_hash}, job_id: {job_id})")
        
        # Update job status to failed with cancellation message
        from app.convex_toolkit.api.background_jobs_convex import update_job_status
        
        update_response = await update_job_status(
            job_id=job_id,
            status="failed",
            error="Cancelled by user"
        )
        
        response = unwrap_convex_response(update_response, context="update_job_status")
        
        if not response.success:
            raise HTTPException(
                status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to cancel job: {response.error or response.message}"
            )
        
        logger.info(f"[CHATGPT_CANCEL] Successfully cancelled job {job_id}")
        
        return {
            "success": True,
            "message": "Import cancelled successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_CANCEL] Failed to cancel job {job_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel import: {str(e)}"
        )

