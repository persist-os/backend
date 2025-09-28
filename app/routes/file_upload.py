"""
File upload API endpoints for chat file attachments.
"""

import os
import uuid
import io
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import JSONResponse
from google.cloud import storage
from google.cloud.exceptions import NotFound
import json
from datetime import datetime, timedelta

from app.auth.auth_service import auth_service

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

# Initialize GCS client
gcs_client = storage.Client()
BUCKET_NAME = os.getenv('GCS_BUCKET_NAME', 'content-image-storage')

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
        # Debug logging for CORS and authentication
        logger.info(f"File upload request received")
        logger.info(f"Request headers: {dict(request.headers)}")
        logger.info(f"Request method: {request.method}")
        logger.info(f"Request URL: {request.url}")
        
        # Get authenticated user ID from request state
        authenticated_user_id = get_user_id(request)
            
        # Security check: Ensure authenticated user can only upload for themselves
        if authenticated_user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail="You can only upload files for your own account"
            )
        # Validate file size (max 10MB)
        max_size = 10 * 1024 * 1024  # 10MB
        file_content = await file.read()
        if len(file_content) > max_size:
            raise HTTPException(
                status_code=413, 
                detail="File size exceeds 10MB limit"
            )
        
        # Validate file type
        allowed_types = [
            'text/plain',
            'text/csv', 
            'application/pdf',
            'application/msword',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'image/jpeg',
            'image/png',
            'image/gif',
            'image/webp',
            'text/markdown'
        ]
        
        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=400,
                detail="File type not supported. Please upload a document or image."
            )
        
        # Use original filename instead of UUID
        original_filename = file.filename or 'unknown_file'
        
        # Use a user-specific temporary folder if no conversation_id provided
        # This allows files to be uploaded before conversation creation
        if conversation_id:
            session_id = conversation_id
            session_folder = f"sessions/{session_id}"
        else:
            # Store in user-specific temporary folder
            session_id = f"temp_{user_id}"
            session_folder = f"sessions/{session_id}"
        
        # Check for existing files with the same name and add counter if needed
        bucket = gcs_client.bucket(BUCKET_NAME)
        blobs = bucket.list_blobs(prefix=f"{session_folder}/")
        
        # Check for existing files with the same name
        base_name, extension = os.path.splitext(original_filename)
        counter = 0
        final_filename = original_filename
        
        for blob in blobs:
            existing_filename = blob.name.split('/')[-1]  # Get just the filename
            if existing_filename == final_filename:
                counter += 1
                final_filename = f"{base_name}_{counter}{extension}"
        
        # Set GCS path using the final filename
        gcs_path = f"{session_folder}/{final_filename}"
        
        # Upload to GCS
        bucket = gcs_client.bucket(BUCKET_NAME)
        blob = bucket.blob(gcs_path)
        
        # Upload file content as bytes with content type
        blob.upload_from_file(
            io.BytesIO(file_content),
            content_type=file.content_type
        )
        
        
        # Generate GCS URL
        gcs_url = f"gs://{BUCKET_NAME}/{gcs_path}"
        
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
        
        logger.info(f"File uploaded successfully: {gcs_url}")
        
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

@router.get("/download/{file_id}")
async def download_file(
    file_id: str,
    user_id: str,
    request: Request = None
):
    """
    Generate a signed URL for downloading a file.
    
    Args:
        file_id: File ID
        user_id: User ID
        request: FastAPI request object
        
    Returns:
        JSON response with signed download URL
    """
    try:
        # Get authenticated user ID from request state
        authenticated_user_id = get_user_id(request)
            
        # Security check: Ensure authenticated user can only download their own files
        if authenticated_user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail="You can only download your own files"
            )
        # Find the file in GCS (this is a simplified approach)
        # In production, you might want to store file metadata in a database
        bucket = gcs_client.bucket(BUCKET_NAME)
        
        # List files with the file_id pattern
        blobs = bucket.list_blobs(prefix=f"sessions/")
        
        target_blob = None
        for blob in blobs:
            if file_id in blob.name:
                target_blob = blob
                break
        
        if not target_blob:
            raise HTTPException(
                status_code=404,
                detail="File not found"
            )
        
        # Generate signed URL (valid for 1 hour)
        signed_url = target_blob.generate_signed_url(
            version="v4",
            expiration=datetime.utcnow() + timedelta(hours=1),
            method="GET"
        )
        
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "download_url": signed_url,
                "filename": target_blob.name.split('/')[-1]
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating download URL: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to generate download URL"
        )

@router.delete("/delete/{file_id}")
async def delete_file(
    file_id: str,
    user_id: str,
    request: Request = None
):
    """
    Delete a file from GCS.
    
    Args:
        file_id: File ID
        user_id: User ID
        request: FastAPI request object
        
    Returns:
        JSON response confirming deletion
    """
    try:
        # Get authenticated user ID from request state
        authenticated_user_id = get_user_id(request)
            
        # Security check: Ensure authenticated user can only delete their own files
        if authenticated_user_id != user_id:
            raise HTTPException(
                status_code=403,
                detail="You can only delete your own files"
            )
        bucket = gcs_client.bucket(BUCKET_NAME)
        
        # Find and delete the file
        blobs = bucket.list_blobs(prefix=f"sessions/")
        
        deleted = False
        for blob in blobs:
            if file_id in blob.name:
                blob.delete()
                deleted = True
                break
        
        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="File not found"
            )
        
        logger.info(f"File deleted successfully: {file_id}")
        
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": "File deleted successfully"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting file: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail="Failed to delete file"
        )
