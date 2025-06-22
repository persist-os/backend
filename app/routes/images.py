from fastapi import APIRouter, Request, HTTPException, status
from typing import List, Optional
import logging
from pydantic import BaseModel, Field
from datetime import datetime

# Setup logger
logger = logging.getLogger(__name__)

router = APIRouter()

class ImageUploadPayload(BaseModel):
    """Payload from the cloud function when an image is uploaded."""
    filename: str
    originalFilename: Optional[str] = None
    bucket: str
    contentType: str
    size: str
    url: str
    storagePath: str
    source: str = "general"
    eventType: str = "upload"

class ImageMetadata(BaseModel):
    """Image metadata for frontend use."""
    url: str
    filename: str
    originalFilename: Optional[str] = None
    uploadedAt: int
    size: Optional[int] = None
    mimeType: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None

@router.post("/api/save-image")
async def save_image_notification(payload: ImageUploadPayload, request: Request):
    """
    Handle image upload notifications from the cloud function.
    This endpoint is called by the cloud function after an image is uploaded to GCS.
    """
    try:
        logger.info(f"Received image upload notification: {payload.filename} from {payload.source}")
        
        # Log the upload for debugging
        logger.debug(f"Image details: bucket={payload.bucket}, size={payload.size}, contentType={payload.contentType}")
        
        # For smart notes, we don't need to do anything special here
        # The frontend will handle attaching images to specific notes
        # This endpoint mainly serves as a webhook receiver and logger
        
        # Parse size to integer if possible
        try:
            size_int = int(payload.size) if payload.size else None
        except (ValueError, TypeError):
            size_int = None
        
        # Create metadata object that could be used by frontend
        image_metadata = ImageMetadata(
            url=payload.url,
            filename=payload.filename,
            originalFilename=payload.originalFilename,
            uploadedAt=int(datetime.now().timestamp() * 1000),  # milliseconds
            size=size_int,
            mimeType=payload.contentType,
            # width and height would need to be determined from image processing
            # which we can add later if needed
        )
        
        logger.info(f"Successfully processed image upload notification for {payload.filename}")
        
        return {
            "success": True,
            "message": "Image upload notification processed",
            "filename": payload.filename,
            "metadata": image_metadata.dict()
        }
        
    except Exception as e:
        logger.error(f"Error processing image upload notification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process image upload: {str(e)}"
        )

@router.get("/api/images/health")
async def images_health_check():
    """Health check endpoint for image service."""
    return {
        "status": "healthy",
        "service": "image_upload",
        "timestamp": datetime.now().isoformat()
    } 