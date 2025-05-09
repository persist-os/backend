from fastapi import APIRouter, Request, HTTPException, status, Body
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.instagram_toolkit.credentials import rebuild_instagram_credentials
from app.instagram_toolkit.channel import fetch_instagram_profile
from app.convex_toolkit.api.insta_convex import store_instagram_full_profile
from app.utility.instagram_auth import create_instagram_auth_url
import logging

router = APIRouter(
    prefix="/instagram",
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

class TaskPayload(BaseModel):
    user_id: str = Field(..., description="Convex user ID")
    credentials: Dict[str, Any] = Field(..., description="Instagram API credentials")
    platform: str = Field("instagram", description="Platform identifier")

@router.post("/full-profile-collect")
async def collect_instagram_data(payload: TaskPayload):
    """
    Uses the Instagram Toolkit to fetch the Instagram profile and all posts for the user,
    and stores all data in Convex.
    """
    try:
        user_id = payload.user_id
        logger.info(f"Starting full Instagram profile collection for user_id={user_id}")
        
        # Rebuild credentials
        try:
            credentials = rebuild_instagram_credentials(payload.credentials)
        except ValueError as e:
            logger.error(f"Invalid Instagram credentials: {str(e)}")
            return {
                "status": "error",
                "error": f"Invalid credentials: {str(e)}"
            }
        
        # Fetch Instagram profile data (user info and media)
        logger.info(f"Fetching Instagram profile data for user_id={user_id}")
        profile_data = await fetch_instagram_profile(credentials)
        
        # Extract data components for storage
        user_profile = profile_data.get("user", {})
        media_posts = profile_data.get("media", [])
        
        # Store data in Convex
        logger.info(f"Storing Instagram profile data for user_id={user_id}")
        store_result = store_instagram_full_profile(
            user_id=user_id,
            profile=user_profile,
            posts=media_posts,
            stories=None,  # Currently not fetched
            reels=None     # Currently not fetched
        )
        
        if not store_result.get("success", False):
            logger.error(f"Failed to store Instagram data: {store_result.get('error')}")
            return {
                "status": "error",
                "error": f"Failed to store data: {store_result.get('error')}"
            }
        
        # Return success response
        logger.info(f"Successfully completed Instagram profile collection for user_id={user_id}")
        return {
            "status": "success",
            "user_data": user_profile,
            "media_count": len(media_posts),
            "store_result": store_result.get("data")
        }
        
    except Exception as e:
        logger.exception(f"Error during Instagram profile collection: {str(e)}")
        return {"status": "error", "error": str(e)}

@router.post("/auth-url")
async def get_instagram_auth_url(request: Dict[str, Any] = Body(...)):
    """
    Generate an Instagram OAuth URL for the user to authenticate with.
    
    Request body should include:
    {
        "userId": "convex-user-id"
    }
    """
    try:
        user_id = request.get("userId")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="userId is required"
            )
        
        # Generate Instagram auth URL
        auth_url = create_instagram_auth_url(user_id)
        
        return {
            "status": "success",
            "auth_url": auth_url
        }
    except Exception as e:
        logger.exception(f"Error generating Instagram auth URL: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

