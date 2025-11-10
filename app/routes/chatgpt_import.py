"""
ChatGPT Import Routes - CHUNKED UPLOAD VERSION

Solves Cloud Run's 32MB request limit by uploading in chunks:
- Client uploads file in 10MB chunks
- Server assembles chunks in memory
- Works with any file size up to 200MB

Maintains backward compatible API for frontend.
"""

from fastapi import APIRouter, UploadFile, HTTPException, Request, File, Header
from pydantic import BaseModel
from typing import Optional
import logging
import uuid
import time
import base64

from app.auth.auth_service import auth_service
from app.convex_toolkit.api.chatgpt_import_convex import check_has_imported, record_import_attempt, mark_import_complete
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.utility.log_sanitizer import sanitize_user_id_for_log
from app.rate_limiter.redis_client import get_redis_client
import json
from fastapi.responses import JSONResponse

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory store for uploads
# Key: upload_id, Value: upload data
# UPLOAD_STORE = {}

# Configuration
MAX_FILE_SIZE_MB = 200
UPLOAD_EXPIRY_SECONDS = 600  # 10 minutes
CHUNK_SIZE_MB = 10  # 10MB chunks to stay under 32MB limit


class UploadUrlResponse(BaseModel):
    upload_url: str
    gcs_url: str  # For compatibility
    file_path: str
    expires_in: int
    chunk_size: int  # Tell frontend to upload in chunks


class ConfirmUploadRequest(BaseModel):
    file_path: str
    filename: str


def _redis_key(upload_id: str) -> str:
    return f"chatgpt_upload:{upload_id}"

async def store_upload_data(upload_id: str, data: dict) -> None:
    redis = await get_redis_client()
    if redis:
        await redis.setex(_redis_key(upload_id), UPLOAD_EXPIRY_SECONDS, json.dumps(data))

async def get_upload_data(upload_id: str) -> dict | None:
    redis = await get_redis_client()
    if not redis:
        return None
    data = await redis.get(_redis_key(upload_id))
    return json.loads(data) if data else None

async def update_upload_data(upload_id: str, data: dict) -> None:
    await store_upload_data(upload_id, data)

async def delete_upload_data(upload_id: str) -> None:
    redis = await get_redis_client()
    if redis:
        await redis.delete(_redis_key(upload_id))


@router.post("/api/v1/chatgpt/upload-url")
async def get_upload_url(http_request: Request):
    """
    Generate upload URL with chunked upload support.
    
    Returns chunk_size so frontend knows to upload in chunks.
    """
    logger.info(f"[CHATGPT_UPLOAD_URL] ===== ENDPOINT HIT =====")
    
    try:
        # 1. Authenticate user
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ User authenticated: {user_hash}")
        
        # 2. Check if already imported
        import_check_response = await check_has_imported(user_id)
        import_check = unwrap_convex_response(import_check_response, context="check_has_imported")
        
        if import_check.success and import_check.data.get("hasImported"):
            raise HTTPException(
                status_code=409,
                detail="You have already imported your ChatGPT data. Each user can only import once."
            )
        
        # 3. Generate upload ID
        upload_id = str(uuid.uuid4())
        
        # Store user_id and initialize chunks list
        await store_upload_data(upload_id, {
            "user_id": user_id,
            "created_at": time.time(),
            "chunks": [],  # Will store chunks as they arrive
            "total_chunks": 0,
            "filename": None
        })
        
        # Clean up old uploads
        current_time = time.time()
        # expired = [k for k, v in UPLOAD_STORE.items() 
        #            if current_time - v["created_at"] > UPLOAD_EXPIRY_SECONDS]
        # for k in expired:
        #     del UPLOAD_STORE[k]
        
        logger.info(f"[CHATGPT_UPLOAD_URL] Generated upload ID: {upload_id}")
        
        # 4. Generate upload URL (force HTTPS in production)
        host = http_request.url.netloc
        scheme = "http" if ("localhost" in host or "127.0.0.1" in host) else "https"
        upload_url = f"{scheme}://{host}/api/v1/chatgpt/upload/{upload_id}"
        
        logger.info(f"[CHATGPT_UPLOAD_URL] ✓ Upload URL: {upload_url}")
        
        return UploadUrlResponse(
            upload_url=upload_url,
            gcs_url=f"local://{upload_id}",
            file_path=upload_id,
            expires_in=UPLOAD_EXPIRY_SECONDS,
            chunk_size=CHUNK_SIZE_MB * 1024 * 1024  # Return in bytes
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_UPLOAD_URL] ❌ Error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# Add OPTIONS handler for CORS preflight requests (chunked upload support)
@router.options("/api/v1/chatgpt/upload/{upload_id}")
async def chatgpt_upload_options(upload_id: str):
    """Handle CORS preflight requests for chunked file upload."""
    return JSONResponse(
        status_code=200,
        content={"message": "OK"},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "PUT, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Content-Range, Authorization",  # ← Key: Content-Range
            "Access-Control-Max-Age": "3600"
        }
    )


@router.put("/api/v1/chatgpt/upload/{upload_id}")
async def receive_upload(
    upload_id: str,
    http_request: Request,
    content_range: Optional[str] = Header(None)
):
    """
    Receive file upload in chunks (bypasses Cloud Run 32MB limit).
    
    Supports chunked uploads via Content-Range header:
    - Content-Range: bytes 0-10485759/45886649 (chunk 1 of 5)
    - Content-Range: bytes 10485760-20971519/45886649 (chunk 2 of 5)
    - etc.
    
    If no Content-Range header, assumes single-shot upload (for small files).
    """
    logger.info(f"[CHATGPT_UPLOAD] Receiving upload: {upload_id}")
    
    try:
        # Check if upload_id exists
        upload_data = await get_upload_data(upload_id)
        if not upload_data:
            logger.error(f"[CHATGPT_UPLOAD] Invalid upload ID: {upload_id}")
            raise HTTPException(status_code=404, detail="Upload ID not found or expired")
        
        # Read chunk content
        chunk_data = await http_request.body()
        chunk_size_mb = len(chunk_data) / (1024 * 1024)
        
        logger.info(f"[CHATGPT_UPLOAD] Received chunk: {chunk_size_mb:.1f}MB")
        
        # upload_data = UPLOAD_STORE[upload_id]
        
        if content_range:
            # Chunked upload
            # Content-Range format: "bytes start-end/total"
            # Example: "bytes 0-10485759/45886649"
            try:
                parts = content_range.replace("bytes ", "").split("/")
                range_part = parts[0]
                total_size = int(parts[1])
                
                start, end = map(int, range_part.split("-"))
                
                logger.info(
                    f"[CHATGPT_UPLOAD] Chunk range: {start}-{end} of {total_size} "
                    f"({(end+1)/total_size*100:.1f}%)"
                )
                
                # Store chunk with its position
                upload_data["chunks"].append({
                    "data": base64.b64encode(chunk_data).decode('utf-8'),
                    "start": start,
                    "end": end
                })
                upload_data["total_size"] = total_size
                await update_upload_data(upload_id, upload_data)
                
                # Check if all chunks received
                total_received = sum(len(c["data"]) for c in upload_data["chunks"])
                
                if total_received >= total_size:
                    # Assemble chunks
                    logger.info(f"[CHATGPT_UPLOAD] All chunks received, assembling...")
                    
                    # Sort chunks by start position
                    sorted_chunks = sorted(upload_data["chunks"], key=lambda c: c["start"])
                    
                    # Combine
                    file_content = b"".join(base64.b64decode(c["data"]) for c in sorted_chunks)
                    file_size_mb = len(file_content) / (1024 * 1024)
                    
                    logger.info(f"[CHATGPT_UPLOAD] ✓ File assembled: {file_size_mb:.1f}MB")
                    
                    # Store assembled file
                    upload_data["file_content"] = base64.b64encode(file_content).decode('utf-8')
                    upload_data["file_size_mb"] = file_size_mb
                    upload_data["chunks"] = []  # Clear chunks to save memory
                    await update_upload_data(upload_id, upload_data)
                    
                    return {
                        "status": "complete",
                        "message": "All chunks received and assembled",
                        "size_mb": round(file_size_mb, 2)
                    }
                else:
                    return {
                        "status": "partial",
                        "message": f"Chunk received ({len(upload_data['chunks'])} chunks so far)",
                        "received_bytes": total_received,
                        "total_bytes": total_size
                    }
                
            except Exception as e:
                logger.error(f"[CHATGPT_UPLOAD] Chunk processing error: {e}", exc_info=True)
                raise HTTPException(status_code=400, detail=f"Invalid Content-Range header: {e}")
        
        else:
            # Single-shot upload (small files)
            file_size_mb = chunk_size_mb
            
            if file_size_mb > 32:
                raise HTTPException(
                    status_code=413,
                    detail=f"File too large for single upload: {file_size_mb:.1f}MB. Use chunked upload."
                )
            
            logger.info(f"[CHATGPT_UPLOAD] Single-shot upload: {file_size_mb:.1f}MB")
            
            upload_data["file_content"] = base64.b64encode(chunk_data).decode('utf-8')
            upload_data["file_size_mb"] = file_size_mb
            await update_upload_data(upload_id, upload_data)
            
            return {
                "status": "complete",
                "message": "File uploaded successfully",
                "size_mb": round(file_size_mb, 2)
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_UPLOAD] ❌ Upload failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/v1/chatgpt/confirm-upload")
async def confirm_upload(request: ConfirmUploadRequest, http_request: Request):
    """
    Confirm upload and process import (same as before).
    """
    logger.info(f"[CHATGPT_CONFIRM] ===== CONFIRMATION ENDPOINT HIT =====")
    
    try:
        # 1. Authenticate
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # 2. Get file content
        upload_id = request.file_path
        
        upload_data = await get_upload_data(upload_id)
        if not upload_data:
            raise HTTPException(
                status_code=404,
                detail="Upload not found or expired. Please try uploading again."
            )
        
        # upload_data = UPLOAD_STORE[upload_id]
        
        if upload_data["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Unauthorized")
        
        file_content_encoded = upload_data.get("file_content")
        if not file_content_encoded:
            raise HTTPException(
                status_code=400,
                detail="File not uploaded yet. Please upload the file first."
            )
        
        file_content = base64.b64decode(file_content_encoded)
        file_size_mb = upload_data["file_size_mb"]
        logger.info(f"[CHATGPT_CONFIRM] ✓ File retrieved: {file_size_mb:.1f}MB")
        
        # 3. Record import attempt
        await record_import_attempt(user_id=user_id)
        
        # 4. Process file directly (streaming)
        from app.background_jobs.chatgpt_import_executor import stream_process_zip
        
        job_id = str(uuid.uuid4())
        logger.info(f"[CHATGPT_CONFIRM] Processing with job_id: {job_id}")
        
        try:
            result = await stream_process_zip(
                file_content=file_content,
                user_id=user_id,
                job_id=job_id,
                filename=request.filename
            )
            
            logger.info(
                f"[CHATGPT_CONFIRM] ✅ Import complete: "
                f"{result['conversations_processed']} conversations"
            )
            
            # Mark complete
            try:
                content_stats = {
                    "conversations": result['conversations_processed'],
                    "totalItems": result['conversations_processed'],
                    "messages": 0
                }
                await mark_import_complete(user_id=user_id, content_processed=content_stats)
            except Exception as e:
                logger.warning(f"[CHATGPT_CONFIRM] Failed to mark complete: {e}")
            
            # Trigger formation
            try:
                from app.background_jobs.job_triggers import trigger_crystal_formation
                formation_job_id = await trigger_crystal_formation(
                    user_id=user_id,
                    trigger_source="chatgpt_import_complete"
                )
                logger.info(f"[CHATGPT_CONFIRM] ✓ Formation triggered: {formation_job_id}")
            except Exception as e:
                logger.warning(f"[CHATGPT_CONFIRM] Formation trigger failed: {e}")
            
            # Clean up
            await delete_upload_data(upload_id)
            
            return {
                "success": True,
                "import_id": job_id,
                "job_id": job_id,
                "message": f"Import complete! {result['conversations_processed']} conversations processed.",
                "status": "completed",
                "conversations_processed": result['conversations_processed'],
                "batches_processed": result['batches_processed']
            }
            
        except Exception as e:
            logger.error(f"[CHATGPT_CONFIRM] ❌ Import failed: {e}", exc_info=True)
            await delete_upload_data(upload_id)
            raise HTTPException(status_code=500, detail=f"Import failed: {str(e)}")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_CONFIRM] ❌ Confirmation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/v1/chatgpt/import/{job_id}/status")
async def get_import_status(job_id: str, http_request: Request):
    """Get import job status."""
    try:
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        from app.convex_toolkit.api.background_jobs_convex import get_job_status
        
        response = await get_job_status(job_id=job_id, user_id=user_id)
        result = unwrap_convex_response(response, context="get_job_status")
        
        if not result.success:
            raise HTTPException(status_code=404, detail="Job not found")
        
        return result.data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CHATGPT_STATUS] Error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))