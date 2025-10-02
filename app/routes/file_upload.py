"""
File upload API endpoints for chat file attachments.
"""

import os
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Request, Query
from fastapi.responses import JSONResponse, Response
from datetime import datetime

from app.auth.auth_service import auth_service
from app.services.file_service import file_service
from app.services.file_validation_service import file_validation_service
from app.services.path_service import path_service

logger = logging.getLogger(__name__)

router = APIRouter()

# Add OPTIONS handler for CORS preflight requests
@router.options("/upload")
async def options_upload():
    """Handle CORS preflight requests for file upload."""
    return JSONResponse(
        status_code=200,
        content={"message": "OK"},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Access-Control-Max-Age": "3600"
        }
    )

def get_user_id(request: Request) -> str:
    """Extract user ID from request state."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=403, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    user_id: str = Form(...),
    conversation_id: Optional[str] = Form(None),
    request: Request = None
):
    """
    Upload a file to GCS and return the file URL.
    
    Args:
        file: The uploaded file
        user_id: User ID
        conversation_id: Optional conversation ID
        request: FastAPI request object
        
    Returns:
        JSON response with file URL and metadata
    """
    try:
        
        # Get authenticated user ID from request state
        authenticated_user_id = get_user_id(request)
            
        # Security check: Ensure authenticated user can only upload for themselves
        if authenticated_user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail="You can only upload files for your own account"
            )
        # Validate file
        file_content = await file.read()
        is_valid, error_message = file_validation_service.validate_file(len(file_content), file.content_type)
        if not is_valid:
            status_code = 413 if "size" in error_message.lower() else 400
            raise HTTPException(status_code=status_code, detail=error_message)
        
        # Generate file path and resolve conflicts
        original_filename = file.filename or 'unknown_file'
        
        if conversation_id:
            session_id = conversation_id
            session_folder = f"sessions/{session_id}"
        else:
            session_id = f"temp_{user_id}"
            session_folder = f"sessions/{session_id}"
        
        # Check for existing files and resolve filename conflicts
        existing_files = file_service.list_files(f"{session_folder}/")
        final_filename = path_service.resolve_filename_conflict(existing_files, original_filename)
        
        # Generate final GCS path
        gcs_path = f"{session_folder}/{final_filename}"
        
        # Upload to GCS using file service
        gcs_url = file_service.upload_file(gcs_path, file_content, file.content_type)
        
        # Create file metadata
        file_metadata = {
            "file_id": final_filename,  # Use final filename as ID
            "original_filename": final_filename,
            "filename": final_filename,  # Use final filename
            "content_type": file.content_type,
            "file_size": len(file_content),
            "gcs_url": gcs_url,
            "uploaded_at": datetime.utcnow().isoformat(),
            "user_id": user_id,
            "conversation_id": conversation_id,
            "session_id": session_id
        }
        
        
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "file_url": gcs_url,
                "file_metadata": file_metadata
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading file: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to upload file"
        )


@router.get("/serve/{file_path:path}")
async def serve_file(
    file_path: str,
    request: Request
):
    """
    Serve files from GCS for frontend display.
    This endpoint provides authenticated access to uploaded files.
    """
    try:
        # Get authenticated user ID from request state
        user_id = get_user_id(request)
        
        # Construct GCS URL from file path
        gcs_url = f"gs://content-image-storage/{file_path}"
        
        # Download file content from GCS
        file_content = file_service.download_file(gcs_url)
        
        # Determine content type from file extension
        content_type = "application/octet-stream"  # Default
        if file_path.lower().endswith(('.jpg', '.jpeg')):
            content_type = "image/jpeg"
        elif file_path.lower().endswith('.png'):
            content_type = "image/png"
        elif file_path.lower().endswith('.gif'):
            content_type = "image/gif"
        elif file_path.lower().endswith('.webp'):
            content_type = "image/webp"
        elif file_path.lower().endswith('.mp4'):
            content_type = "video/mp4"
        elif file_path.lower().endswith('.pdf'):
            content_type = "application/pdf"
        elif file_path.lower().endswith('.txt'):
            content_type = "text/plain"
        
        # Return file content with appropriate headers
        return Response(
            content=file_content,
            media_type=content_type,
            headers={
                "Cache-Control": "public, max-age=3600",  # Cache for 1 hour
                "Content-Disposition": f"inline; filename={os.path.basename(file_path)}"
            }
        )
        
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")
    except Exception as e:
        logger.error(f"[FileServe] Error serving file {file_path}: {str(e)}")
        raise HTTPException(status_code=500, detail="Error serving file")

