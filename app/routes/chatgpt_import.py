"""
ChatGPT Import Routes - STREAMING with BACKWARD COMPATIBLE API

Maintains the same API for frontend (no frontend changes needed):
- POST /api/v1/chatgpt/upload-url - Returns upload URL (now local, not GCS)
- POST /api/v1/chatgpt/confirm-upload - Triggers import (now streaming)
- PUT /api/v1/chatgpt/upload/{upload_id} - Receives file upload
- GET /api/v1/chatgpt/import/{job_id}/status - Check status

Backend uses streaming, but API stays the same!
"""

from fastapi import APIRouter, UploadFile, HTTPException, Request, File
from pydantic import BaseModel
import logging
import uuid
import time

from app.auth.auth_service import auth_service
from app.background_jobs.job_triggers import trigger_chatgpt_import
from app.background_jobs.types.job_types import JobPriority
from app.convex_toolkit.api.chatgpt_import_convex import check_has_imported, record_import_attempt
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.utility.log_sanitizer import sanitize_user_id_for_log

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory store for uploads (simple, works for Cloud Run with Redis fallback if needed)
# Key: upload_id, Value: (user_id, file_content, filename, timestamp)
UPLOAD_STORE = {}

# Configuration
MAX_FILE_SIZE_MB = 150
UPLOAD_EXPIRY_SECONDS = 600  # 10 minutes


class UploadUrlResponse(BaseModel):
    upload_url: str
    gcs_url: str  # For compatibility, but not actually GCS
    file_path: str
    expires_in: int


class ConfirmUploadRequest(BaseModel):
    file_path: str
    filename: str


@router.post("/api/v1/chatgpt/upload-url")
async def get_upload_url(http_request: Request):
    """
    Generate upload URL (STREAMING VERSION - returns local URL, not GCS).
    
    Frontend thinks it's getting a GCS signed URL, but it's actually
    our own backend endpoint. This allows us to stream process without
    frontend changes!
    
    Returns:
        {
            "upload_url": "https://backend/api/v1/chatgpt/upload/{id}",
            "gcs_url": "local://...",  # Fake, for compatibility
            "file_path": "{upload_id}",
            "expires_in": 600
        }
    """
    logger.info(f"[CHATGPT_UPLOAD_URL] ===== ENDPOINT HIT =====")
    
    try:
        # 1. Authenticate user
        logger.info(f"[CHATGPT_UPLOAD_URL] Step 1: Authenticating user...")
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ User authenticated: {user_hash}")
        
        # 2. Check if already imported
        logger.info(f"[CHATGPT_UPLOAD_URL] Step 2: Checking import history...")
        import_check_response = await check_has_imported(user_id)
        import_check = unwrap_convex_response(import_check_response, context="check_has_imported")
        
        if import_check.success and import_check.data.get("hasImported"):
            logger.warning(f"[CHATGPT_UPLOAD_URL] ⚠️ User already imported")
            raise HTTPException(
                status_code=409,
                detail="You have already imported your ChatGPT data. Each user can only import once."
            )
        
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ User has not imported yet")
        
        # 3. Generate upload ID
        upload_id = str(uuid.uuid4())
        
        # Store user_id for this upload
        UPLOAD_STORE[upload_id] = {
            "user_id": user_id,
            "created_at": time.time(),
            "file_content": None,
            "filename": None
        }
        
        # Clean up old uploads (> 10 minutes)
        current_time = time.time()
        expired = [k for k, v in UPLOAD_STORE.items() 
                   if current_time - v["created_at"] > UPLOAD_EXPIRY_SECONDS]
        for k in expired:
            del UPLOAD_STORE[k]
        
        logger.info(f"[CHATGPT_UPLOAD_URL] Generated upload ID: {upload_id}")
        
        # 4. Generate upload URL (our own backend)
        # Force HTTPS in production (load balancer terminates SSL, so scheme might be http)
        host = http_request.url.netloc
        
        # Always use HTTPS for external URLs (load balancer handles SSL termination)
        if "localhost" in host or "127.0.0.1" in host:
            scheme = "http"  # Local development
        else:
            scheme = "https"  # Production (force HTTPS)
        
        upload_url = f"{scheme}://{host}/api/v1/chatgpt/upload/{upload_id}"
        
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ Upload URL: {upload_url}")
        
        return UploadUrlResponse(
            upload_url=upload_url,
            gcs_url=f"local://{upload_id}",  # Fake GCS URL for compatibility
            file_path=upload_id,
            expires_in=UPLOAD_EXPIRY_SECONDS
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_UPLOAD_URL] ❌ Error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/api/v1/chatgpt/upload/{upload_id}")
async def receive_upload(upload_id: str, http_request: Request):
    """
    Receive file upload (STREAMING VERSION - stores in memory).
    
    Frontend PUTs the file here (thinking it's GCS), we store it in memory
    temporarily until confirm_upload is called.
    
    This endpoint doesn't need authentication - the upload_id is the auth token.
    """
    logger.info(f"[CHATGPT_UPLOAD] Receiving upload: {upload_id}")
    
    try:
        # Check if upload_id exists
        if upload_id not in UPLOAD_STORE:
            logger.error(f"[CHATGPT_UPLOAD] Invalid upload ID: {upload_id}")
            raise HTTPException(status_code=404, detail="Upload ID not found or expired")
        
        # Read file content
        file_content = await http_request.body()
        file_size_mb = len(file_content) / (1024 * 1024)
        
        logger.info(f"[CHATGPT_UPLOAD] Received {file_size_mb:.1f}MB")
        
        # Validate size
        if file_size_mb > MAX_FILE_SIZE_MB:
            raise HTTPException(
                status_code=413,
                detail=f"File too large: {file_size_mb:.1f}MB (max {MAX_FILE_SIZE_MB}MB)"
            )
        
        # Store file content
        UPLOAD_STORE[upload_id]["file_content"] = file_content
        UPLOAD_STORE[upload_id]["file_size_mb"] = file_size_mb
        
        logger.info(f"[CHATGPT_UPLOAD] ✓ Upload stored: {upload_id}")
        
        return {"status": "success", "message": "File uploaded successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_UPLOAD] ❌ Upload failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/v1/chatgpt/confirm-upload")
async def confirm_upload(request: ConfirmUploadRequest, http_request: Request):
    """
    Confirm upload and trigger import (STREAMING VERSION).
    
    Frontend calls this after PUT completes. We process the file
    that was stored in memory during the PUT.
    
    Args:
        file_path: Upload ID (from upload-url response)
        filename: Original filename
    
    Returns:
        {
            "job_id": "xxx",
            "message": "Import started",
            "status": "processing"
        }
    """
    logger.info(f"[CHATGPT_CONFIRM] ===== CONFIRMATION ENDPOINT HIT =====")
    logger.info(f"[CHATGPT_CONFIRM] File path: {request.file_path}")
    logger.info(f"[CHATGPT_CONFIRM] Filename: {request.filename}")
    
    try:
        # 1. Authenticate user
        logger.info(f"[CHATGPT_CONFIRM] Step 1: Authenticating user...")
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CHATGPT_CONFIRM] ✓ User authenticated: {user_hash}")
        
        # 2. Get file content from store
        upload_id = request.file_path
        
        if upload_id not in UPLOAD_STORE:
            logger.error(f"[CHATGPT_CONFIRM] Upload not found: {upload_id}")
            raise HTTPException(
                status_code=404,
                detail="Upload not found or expired. Please try uploading again."
            )
        
        upload_data = UPLOAD_STORE[upload_id]
        
        # Verify user_id matches
        if upload_data["user_id"] != user_id:
            logger.error(f"[CHATGPT_CONFIRM] User mismatch for upload {upload_id}")
            raise HTTPException(status_code=403, detail="Unauthorized")
        
        file_content = upload_data.get("file_content")
        if not file_content:
            logger.error(f"[CHATGPT_CONFIRM] No file content for upload {upload_id}")
            raise HTTPException(
                status_code=400,
                detail="File not uploaded yet. Please upload the file first."
            )
        
        file_size_mb = upload_data["file_size_mb"]
        logger.info(f"[CHATGPT_CONFIRM] ✓ File retrieved: {file_size_mb:.1f}MB")
        
        # 3. Record import attempt
        logger.info(f"[CHATGPT_CONFIRM] Step 2: Recording import attempt...")
        record_response = await record_import_attempt(user_id=user_id)
        
        record_result = unwrap_convex_response(record_response, context="record_import_attempt")
        if not record_result.success:
            logger.warning(f"[CHATGPT_CONFIRM] Failed to record attempt: {record_result.error}")
        
        logger.info(f"[CHATGPT_CONFIRM] ✓ Import attempt recorded")
        
        # 4. Process file directly (streaming, fast!)
        # We process here instead of background job because:
        # - Convex has 1MB payload limit (can't pass file)
        # - Redis would need special handling
        # - Streaming processing is fast (30s-2min)
        # - User already waited for upload
        
        logger.info(f"[CHATGPT_CONFIRM] Step 3: Processing import (streaming)...")
        
        # Import the executor
        from app.background_jobs.chatgpt_import_executor import stream_process_zip
        from app.convex_toolkit.api.chatgpt_import_convex import mark_import_complete
        
        # Create a simple job record for tracking
        import uuid
        job_id = str(uuid.uuid4())
        
        logger.info(f"[CHATGPT_CONFIRM] Processing with job_id: {job_id}")
        
        try:
            # Process file (streaming, fast)
            result = await stream_process_zip(
                file_content=file_content,
                user_id=user_id,
                job_id=job_id,
                filename=request.filename
            )
            
            logger.info(
                f"[CHATGPT_CONFIRM] ✅ Import complete: "
                f"{result['conversations_processed']} conversations, "
                f"{result['batches_processed']} batches"
            )
            
            # Mark import as complete
            try:
                content_stats = {
                    "conversations": result['conversations_processed'],
                    "totalItems": result['conversations_processed'],
                    "messages": 0
                }
                await mark_import_complete(user_id=user_id, content_processed=content_stats)
                logger.info(f"[CHATGPT_CONFIRM] ✓ Marked as complete")
            except Exception as e:
                logger.warning(f"[CHATGPT_CONFIRM] Failed to mark complete: {e}")
            
            # Trigger crystal formation
            try:
                from app.background_jobs.job_triggers import trigger_crystal_formation
                formation_job_id = await trigger_crystal_formation(
                    user_id=user_id,
                    trigger_source="chatgpt_import_complete"
                )
                logger.info(f"[CHATGPT_CONFIRM] ✓ Formation triggered: {formation_job_id}")
            except Exception as e:
                logger.warning(f"[CHATGPT_CONFIRM] Formation trigger failed: {e}")
            
            # Clean up upload data
            del UPLOAD_STORE[upload_id]
            logger.info(f"[CHATGPT_CONFIRM] ✓ Upload data cleaned up")
            
            return {
                "job_id": job_id,
                "message": f"Import complete! {result['conversations_processed']} conversations processed.",
                "status": "completed",
                "conversations_processed": result['conversations_processed'],
                "batches_processed": result['batches_processed']
            }
            
        except Exception as e:
            logger.error(f"[CHATGPT_CONFIRM] ❌ Import failed: {e}", exc_info=True)
            # Clean up on error
            if upload_id in UPLOAD_STORE:
                del UPLOAD_STORE[upload_id]
            raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_CONFIRM] ❌ Confirmation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/v1/chatgpt/import/{job_id}/status")
async def get_import_status(job_id: str, http_request: Request):
    """
    Get import job status.
    
    Returns:
        {
            "job_id": "xxx",
            "status": "running",  # queued, running, completed, failed
            "progress": "Processing batch 5/50...",
            "conversations_processed": 100,
            "total_conversations": 1000
        }
    """
    try:
        # Authenticate
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # Get job status from Convex
        from app.convex_toolkit.api.background_jobs_convex import get_job_status
        
        response = await get_job_status(job_id=job_id, user_id=user_id)
        result = unwrap_convex_response(response, context="get_job_status")
        
        if not result.success:
            raise HTTPException(status_code=404, detail="Job not found")
        
        return result.data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_STATUS] Error getting status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))