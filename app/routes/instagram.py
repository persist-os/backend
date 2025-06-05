from fastapi import APIRouter, Request, HTTPException, status, Body
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.convex_toolkit.api.insta_convex import store_instagram_posts_bulk
from app.utility.instagram_auth import create_instagram_auth_url
from app.convex_toolkit.api.insta_convex import get_instagram_tokens, store_instagram_profile_data
import logging
from fastapi.responses import JSONResponse

router = APIRouter(
    prefix="/instagram",
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)


class TaskPayload(BaseModel):
    user_id: str = Field(..., description="Convex user ID")

@router.post("/full-profile-collect")
async def collect_instagram_data(payload: TaskPayload):
    """
    Uses the Instagram Toolkit to fetch the Instagram profile and all posts for the user,
    and stores all data in Convex. Credentials are fetched from Convex.
    """
    try:
        user_id = payload.user_id
        logger.info(f"Starting full Instagram profile collection for user_id={user_id}")

        # Fetch credentials from Convex
        token_response = await get_instagram_tokens(user_id)
        logger.info(f"Convex token response: {token_response}")
        if not token_response.get('success'):
            return {"status": "error", "error": f"Failed to get Instagram credentials: {token_response.get('error', {}).get('message')}"}

        tokens = token_response.get('data', {}).get('tokens', [])
        if not tokens:
            return {"status": "error", "error": "No tokens found in response"}

        instagram_id = tokens[0].get('accountId')
        token = tokens[0]
        logger.info(f"Using token: {token}")

        # Fetch Instagram profile data (user info and media)
        logger.info(f"Fetching Instagram profile data for user_id={user_id}")
        profile_data = await fetch_user_data(token.get('accessToken'))

        # Store profile data in Convex
        store_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=profile_data.get("username")
        )
        if not store_result.get('success'):
            logger.error(f"Failed to store Instagram profile: {store_result.get('error', {}).get('message')}")
            return {"status": "error", "error": f"Failed to store profile: {store_result.get('error', {}).get('message')}"}
        logger.info(f"Successfully stored Instagram profile for user_id={user_id}")

        # Perform full data collection
        media_data = await fetch_media_data(token.get('accessToken'))
        logger.info(f"Successfully fetched Instagram media for user_id={user_id}")

        # Store media data in Convex using the bulk posts endpoint
        posts = media_data if isinstance(media_data, list) else media_data.get("data") or []
        store_result = await store_instagram_posts_bulk(
            user_id=user_id,
            posts=posts
        )
        if not store_result.get('success'):
            logger.error(f"Failed to store Instagram data: {store_result.get('error', {}).get('message')}")
            return {
                "status": "error",
                "error": f"Failed to store data: {store_result.get('error', {}).get('message')}",
                "convex_response": store_result
            }
        logger.info(f"Successfully stored Instagram media for user_id={user_id}")

        # Return success response
        logger.info(f"Successfully completed Instagram profile collection for user_id={user_id}")
        return {
            "status": "success",
            "user_data": profile_data,
            "media_data": media_data,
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
    logger.info(f"[/instagram/auth-url] Incoming request body: {request}")
    try:
        user_id = request.get("userId")
        logger.info(f"[/instagram/auth-url] user_id: {user_id}")
        if not user_id:
            logger.error(f"[/instagram/auth-url] Missing userId in request: {request}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="userId is required"
            )
        # Generate Instagram auth URL
        auth_url = create_instagram_auth_url(user_id)
        logger.info(f"[/instagram/auth-url] Returning auth_url: {auth_url}")
        return {
            "status": "success",
            "auth_url": auth_url
        }
    except Exception as e:
        logger.exception(f"[/instagram/auth-url] Error generating Instagram auth URL. Request: {request} Exception: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )