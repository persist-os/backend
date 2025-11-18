"""
File upload API endpoints for chat file attachments.
"""

import os
import logging
import mimetypes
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

# OPTIONS handler removed - now handled by centralized CORS middleware
# Investigation: chatgpt_upload_cors_failure_2025_11_10.md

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
        try:
            existing_files = file_service.list_files(f"{session_folder}/")
        except Exception as e:
            logger.warning(f"Could not list existing files: {str(e)}, proceeding with upload")
            existing_files = []
        
        final_filename = path_service.resolve_filename_conflict(existing_files, original_filename)
        
        # Generate final GCS path
        gcs_path = f"{session_folder}/{final_filename}"
        
        # Upload to GCS using file service
        gcs_url = file_service.upload_file(gcs_path, file_content, file.content_type)
        
        # Return flat structure matching Convex schema (camelCase)
        # Convex schema is SSOT - all layers must match
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "file_url": gcs_url,  # Keep for backward compatibility
                "fileUrl": gcs_url,  # Convex camelCase
                "originalFilename": final_filename,  # Convex camelCase
                "filename": final_filename,
                "contentType": file.content_type,  # Convex camelCase
                "fileSize": len(file_content),  # Convex camelCase
                "gcsUrl": gcs_url,  # Convex camelCase
                "conversationId": conversation_id if conversation_id else None,  # Convex camelCase (optional)
            }
        )
        
    except HTTPException:
        raise
    except FileNotFoundError as e:
        logger.error(f"File not found during upload: {str(e)}")
        raise HTTPException(
            status_code=404,
            detail="Upload destination not accessible"
        )
    except Exception as e:
        logger.error(f"Error uploading file: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="An error occurred while uploading your file. Please try again."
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
        
        # Determine content type using mimetypes library
        content_type, _ = mimetypes.guess_type(file_path)
        if not content_type:
            content_type = "application/octet-stream"
        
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

