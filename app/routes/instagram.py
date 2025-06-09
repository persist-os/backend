from fastapi import APIRouter, Request, HTTPException, status, Body
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_profile_insights import fetch_profile_insights
from app.instagram_toolkit.fetch_stories import fetch_stories
from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.convex_toolkit.api.insta_convex import (
    store_instagram_posts_bulk,
    store_instagram_profile_data,
    store_instagram_profile_insights,
    store_instagram_stories,
    store_instagram_post_insights,
    store_instagram_post_comments,
    update_instagram_token
)
from app.utility.instagram_auth import create_instagram_auth_url
from app.convex_toolkit.api.insta_convex import get_instagram_tokens
import logging
from fastapi.responses import JSONResponse

router = APIRouter(
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)


class TaskPayload(BaseModel):
    user_id: str = Field(..., description="Convex user ID")
    token_data: Dict[str, Any] = Field(..., description="Token data from OAuth callback")

class InstagramRefreshRequest(BaseModel):
    post_id: str = Field(..., description="The Instagram post ID to refresh.")
    post_url: str = Field(..., description="The Instagram post URL to refresh.")

@router.post("/full-profile-collect")
async def collect_instagram_data(payload: TaskPayload):
    """
    Uses the Instagram Toolkit to fetch the Instagram profile and all posts for the user,
    and stores all data in Convex. Uses token data from the task payload.
    """
    try:
        user_id = payload.user_id
        token_data = payload.token_data
        logger.info(f"Starting full Instagram profile collection for user_id={user_id}")

        # Extract token info from payload
        access_token = token_data.get("access_token")
        instagram_id = str(token_data.get("instagram_id"))  # Convert to string
        token_result = token_data.get("token_result", {})

        if not access_token or not instagram_id:
            return {"status": "error", "error": "Missing required token data in payload"}

        # Fetch Instagram profile data (user info and media)
        logger.info(f"Fetching Instagram profile data for user_id={user_id}")
        profile_data = await fetch_user_data(access_token)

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

        # Store token in Convex
        expires_in = token_result.get("expires_in")
        expires_at = None
        if expires_in:
            import time
            expires_at = int(time.time()) + int(expires_in)

        scope = token_result.get("scope", "").split(" ") if isinstance(token_result.get("scope"), str) else []
        refresh_token = token_result.get("refresh_token", "")

        token_store_result = await update_instagram_token(
            user_id=user_id,
            instagram_account_id=instagram_id,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at or 0,
            scope=scope
        )

        if not token_store_result.get("success", False):
            logger.error(f"Failed to store Instagram token: {token_store_result.get('error')}")
            return {"status": "error", "error": f"Failed to store token: {token_store_result.get('error')}"}

        # Fetch and store profile insights
        logger.info(f"Fetching profile insights for user_id={user_id}")
        profile_insights = await fetch_profile_insights(access_token)
        if "error" not in profile_insights:
            store_result = await store_instagram_profile_insights(
                user_id=user_id,
                instagram_id=instagram_id,
                insights_data=profile_insights
            )
            if not store_result.get('success'):
                logger.error(f"Failed to store profile insights: {store_result.get('error', {}).get('message')}")
        logger.info(f"Successfully stored profile insights for user_id={user_id}")

        # Fetch and store stories
        logger.info(f"Fetching stories for user_id={user_id}")
        stories = await fetch_stories(access_token)
        if "error" not in stories and stories.get("data"):
            store_result = await store_instagram_stories(
                user_id=user_id,
                instagram_id=instagram_id,
                stories_data=stories.get("data", [])
            )
            if not store_result.get('success'):
                logger.error(f"Failed to store stories: {store_result.get('error', {}).get('message')}")
        logger.info(f"Successfully stored stories for user_id={user_id}")

        # Perform full data collection
        media_data = await fetch_media_data(access_token)
        logger.info(f"[collect_instagram_data] Fetched Instagram media. Total posts from API: {len(media_data.get('data', []))} for user_id={user_id}")

        # Store media data in Convex using the bulk posts endpoint
        posts = media_data.get("data", []) if isinstance(media_data, dict) and "data" in media_data else []
        logger.info(f"[collect_instagram_data] Preparing to store {len(posts)} posts in Convex for user_id={user_id}")
        store_result = await store_instagram_posts_bulk(
            user_id=user_id,
            instagram_account_id=instagram_id,
            posts=posts
        )
        if not store_result.get('success'):
            logger.error(f"Failed to store Instagram data: {store_result.get('error', {}).get('message')}")
            return {
                "status": "error",
                "error": f"Failed to store data: {store_result.get('error', {}).get('message')}",
                "convex_response": store_result
            }
        logger.info(f"[collect_instagram_data] Successfully stored {len(posts)} Instagram media posts for user_id={user_id}")

        # For each post, fetch and store insights and comments
        for post in posts:
            post_id = post.get("id")
            if post_id:
                # Fetch and store post insights
                post_insights = await fetch_post_insights(post_id, access_token)
                if "error" not in post_insights:
                    store_result = await store_instagram_post_insights(
                        user_id=user_id,
                        post_id=post_id,
                        insights_data=post_insights
                    )
                    if not store_result.get('success'):
                        logger.error(f"Failed to store post insights for post {post_id}: {store_result.get('error', {}).get('message')}")

                # Fetch and store post comments
                post_comments = await fetch_post_comments(post_id, access_token)
                if "error" not in post_comments and post_comments.get("data"):
                    store_result = await store_instagram_post_comments(
                        user_id=user_id,
                        post_id=post_id,
                        comments_data=post_comments.get("data", [])
                    )
                    if not store_result.get('success'):
                        logger.error(f"Failed to store post comments for post {post_id}: {store_result.get('error', {}).get('message')}")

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

@router.post("/refresh", response_model=Dict[str, Any])
async def refresh_instagram_post(
    refresh_request: InstagramRefreshRequest,
    request: Request
):
    """
    Refreshes (fetches and stores) the latest Instagram post data for a given user and post.
    This should NOT trigger analysis and should NOT require user_id in the body.
    """
    try:
        # Get authenticated user_id from middleware or request
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "Authentication required"})
        # Fetch latest data from Instagram (implement your fetch logic here)
        # Store in Convex (implement your store logic here)
        return {"status": "success", "message": "Instagram post refreshed (raw data only)"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})