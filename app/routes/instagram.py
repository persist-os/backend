from fastapi import APIRouter, Request, HTTPException, status, Body, Query
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_profile_insights import fetch_profile_insights
from app.instagram_toolkit.fetch_stories import fetch_stories
from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.instagram_toolkit.fetch_media_by_id import fetch_media_by_id
from app.convex_toolkit.api.insta_convex import (
    store_unified_instagram_posts,
    store_instagram_posts_bulk,
    store_instagram_post,
    store_instagram_profile_data,
    update_instagram_token,
    get_instagram_tokens,
    get_instagram_account,
    get_instagram_accounts,
    store_instagram_tracker_analysis,
    store_instagram_post_analysis,
    get_webhook_subscription,
    get_webhook_engagement_summary,
    get_instagram_story_insights,
    get_instagram_posts_by_user_id
)
import logging
import asyncio
import json
import time
from fastapi.responses import JSONResponse
from app.agents.instagram.batch_analysis import analyze_post_batch
from app.agents.instagram.runner import analyze_post, user_analytics
from app.utility.json_to_markdown import clean_instagram_post_insights, clean_instagram_activity_insights
from app.utility.instagram_auth import create_instagram_auth_url
from app.instagram_toolkit.webhook_manager import (
    subscribe_to_webhooks,
    unsubscribe_from_webhooks,
    get_webhook_subscription_status
)
from app.config import CONVEX_HTTP_URL
import httpx
from app.instagram_toolkit.refresh_demographics import refresh_instagram_demographics

# Performance monitoring constants
MAX_BREAKDOWN_ITEMS = 100  # Limit breakdown arrays to prevent performance issues
PERFORMANCE_THRESHOLD_MS = 10000  # 10 seconds threshold for performance warnings

router = APIRouter(
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

# Separate router for background tasks (no prefix needed)
background_router = APIRouter(
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

def limit_breakdown_data(breakdown_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Limit breakdown arrays to prevent performance issues with large datasets.
    """
    limited_data = {}
    for key, value in breakdown_data.items():
        if isinstance(value, list) and len(value) > MAX_BREAKDOWN_ITEMS:
            logger.info(f"Limiting {key} from {len(value)} to {MAX_BREAKDOWN_ITEMS} items for performance")
            limited_data[key] = value[:MAX_BREAKDOWN_ITEMS]
        else:
            limited_data[key] = value
    return limited_data

class PerformanceTimer:
    """Performance timer for monitoring expensive operations."""
    
    def __init__(self, operation_name: str):
        self.operation_name = operation_name
        self.start_time = time.time()
        logger.info(f"⏱️ Starting {operation_name}")
    
    def end(self) -> float:
        duration = time.time() - self.start_time
        logger.info(f"✅ {self.operation_name} completed in {duration:.2f}s")
        if duration > PERFORMANCE_THRESHOLD_MS / 1000:
            logger.warning(f"⚠️ {self.operation_name} took {duration:.2f}s (exceeded {PERFORMANCE_THRESHOLD_MS/1000}s threshold)")
        return duration

class TaskPayload(BaseModel):
    user_id: str = Field(..., description="Convex user ID")
    token_data: Dict[str, Any] = Field(..., description="Token data from OAuth callback")

class InstagramRefreshRequest(BaseModel):
    post_id: str = Field(..., description="The Instagram post ID to refresh.")
    post_url: str = Field(..., description="The Instagram post URL to refresh.")

class AccountInsightsRequest(BaseModel):
    """Request model for Instagram account insights."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    instagram_account_id: str = Field(..., description="The Instagram account ID to analyze. Required for insights generation.")
    max_posts: Optional[int] = Field(50, description="Maximum number of posts to analyze. Defaults to 50. Use a large number like 1000 for all posts.")
    include_stories: Optional[bool] = Field(True, description="Whether to include stories in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all post analyses, even if they exist.")

class AnalyticsRequest(BaseModel):
    """Request model for Instagram analytics"""
    user_id: str = Field(..., description="The user ID for authentication")
    format: Optional[str] = Field(default="json", description="Response format: 'json', 'markdown', or 'both'")

class PostAnalysisRequest(BaseModel):
    """Request model for Instagram post analysis"""
    post_id: str = Field(..., description="The Instagram post ID to analyze")
    user_id: str = Field(..., description="The user ID for authentication")
    format: Optional[str] = Field(default="json", description="Response format: 'json', 'markdown', or 'both'")

class RefreshDemographicsRequest(BaseModel):
    user_id: str = Field(..., description="Convex user ID")
    expires_at: Optional[int] = Field(0, description="Token expiration timestamp (optional)")
    scope: Optional[list] = Field(None, description="List of permission scopes (optional)")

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
                detail="We need your user ID to connect your Instagram account. Thanks for being here—let's get you set up!"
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
            detail="Oops! Something unexpected happened while setting up your Instagram connection. Thanks for your patience—our team is on it! Keep creating amazing content!"
        )

@background_router.post("/instagram/full-profile-collect")
async def collect_instagram_data(payload: TaskPayload):
    """
    Uses the Instagram Toolkit to fetch the Instagram profile and all posts for the user,
    and stores all data in Convex. Uses token data from the task payload.
    """
    try:
        user_id = payload.user_id
        token_data = payload.token_data
        logger.info(f"Starting full Instagram profile collection for user_id={user_id}")

        # Extract token info from payload (following working script pattern)
        access_token = token_data.get("access_token")
        instagram_id = str(token_data.get("instagram_id"))  # Convert to string

        if not access_token or not instagram_id:
            return {"status": "error", "error": "We couldn't find your Instagram connection details. No worries—let's reconnect and get you back to creating! Your content journey is worth it."}

        # Step 1: Fetch Instagram profile data (user info and media)
        logger.info(f"Fetching Instagram profile data for user_id={user_id}")
        profile_data = await fetch_user_data(access_token)

        # Step 2: Fetch profile insights to include with profile data
        logger.info(f"Fetching profile insights for user_id={user_id}")
        profile_insights = await fetch_profile_insights(access_token)
        if "error" in profile_insights:
            logger.warning(f"Could not fetch profile insights: {profile_insights.get('error')}")
            profile_insights = None
        else:
            logger.info("✅ Profile insights fetched successfully")

        # Step 3: Prepare token data (following working script pattern)
        logger.info(f"Preparing token data for user_id={user_id}")
        
        # Calculate token expiry (Instagram tokens typically last 60 days) - same as working script
        expires_in = 60 * 24 * 60 * 60  # 60 days in seconds
        expires_at = int(time.time()) + expires_in
        
        token_data = {
            "accessToken": access_token,
            "expiryDate": expires_at,
            "scope": "user_profile,user_media",
            "lastRefreshed": int(time.time() * 1000)
        }
        
        logger.info(f"✅ Token data prepared:")
        logger.info(f"   • Access Token: {access_token[:20]}...")
        logger.info(f"   • Expires At: {expires_at}")
        logger.info(f"   • Scope: {token_data['scope']}")

        # Step 4: Store Instagram account data (following working script pattern)
        logger.info(f"Storing Instagram account data for user_id={user_id}")
        
        # Extract breakdown data from profile insights if available (same as working script)
        breakdown_data = {}
        if profile_insights and isinstance(profile_insights, dict):
            # Only add non-None values to breakdown_data (same as working script)
            if profile_insights.get("age_breakdown") is not None:
                breakdown_data["age_breakdown"] = profile_insights.get("age_breakdown")
            if profile_insights.get("city_breakdown") is not None:
                breakdown_data["city_breakdown"] = profile_insights.get("city_breakdown")
            if profile_insights.get("contact_button_type_breakdown") is not None:
                breakdown_data["contact_button_type_breakdown"] = profile_insights.get("contact_button_type_breakdown")
            if profile_insights.get("country_breakdown") is not None:
                breakdown_data["country_breakdown"] = profile_insights.get("country_breakdown")
            if profile_insights.get("follow_type_breakdown") is not None:
                breakdown_data["follow_type_breakdown"] = profile_insights.get("follow_type_breakdown")
            if profile_insights.get("gender_breakdown") is not None:
                breakdown_data["gender_breakdown"] = profile_insights.get("gender_breakdown")
            if profile_insights.get("media_product_type_breakdown") is not None:
                breakdown_data["media_product_type_breakdown"] = profile_insights.get("media_product_type_breakdown")
            if profile_insights.get("insights") is not None:
                breakdown_data["insights"] = profile_insights.get("insights")
            if profile_insights.get("pagination") is not None:
                breakdown_data["pagination"] = profile_insights.get("pagination")
            if profile_insights.get("diffs") is not None:
                breakdown_data["diffs"] = profile_insights.get("diffs")
            
            # Apply performance limits to breakdown data (same as working script)
            breakdown_data = limit_breakdown_data(breakdown_data)
        
        # Monitor storage operation performance
        storage_timer = PerformanceTimer("Instagram account data storage")
        store_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=profile_data.get("username") or "",
            token_data=token_data,
            **breakdown_data  # Use **breakdown_data like working script
        )
        storage_timer.end()
        
        if not store_result.get("success"):
            logger.error(f"Failed to store Instagram account data: {store_result.get('error')}")
            return {"status": "error", "error": "We're having a moment saving your Instagram account data. No worries—your content is safe! Try refreshing and let's get back to creating."}

        logger.info("✅ Instagram account data stored successfully")
        logger.info(f"   • Status: {store_result.get('status')}")
        logger.info(f"   • Account ID: {store_result.get('instagramAccountId')}")

        # Step 5: Fetch initial 25 posts (same as working script)
        logger.info(f"Fetching initial 25 posts for user_id={user_id}")
        
        from app.instagram_toolkit.unified_media_fetch import unified_media_fetch
        
        # Monitor media fetch performance
        media_fetch_timer = PerformanceTimer("Instagram media fetch")
        unified_result = await unified_media_fetch(
            user_id=user_id,
            access_token=access_token,
            instagram_account_id=instagram_id,
            limit=25  # Fetch first 25 posts (same as working script)
        )
        media_fetch_timer.end()
        
        if not unified_result.get('success'):
            logger.error(f"Failed to fetch unified Instagram data: {unified_result.get('error')}")
            return {"status": "error", "error": "Your Instagram data is taking a little longer than expected to load. Thanks for your patience—great things take time! Keep creating while we work on this."}
        
        posts_processed = unified_result.get("processed", 0)
        total_fetched = unified_result.get("total_fetched", 0)
        has_more_posts = unified_result.get("has_more_posts", False)
        next_url = unified_result.get("next_url")
        
        logger.info(f"✅ Initial fetch completed:")
        logger.info(f"   • Posts processed: {posts_processed}")
        logger.info(f"   • Total fetched: {total_fetched}")
        logger.info(f"   • Has more posts: {has_more_posts}")
        logger.info(f"   • Next URL: {next_url[:100] if next_url else 'None'}...")

        # Return success response
        logger.info(f"Successfully completed Instagram profile collection for user_id={user_id}")
        return {
            "status": "success",
            "user_data": profile_data,
            "unified_result": unified_result,
            "message": f"Successfully processed {posts_processed} posts"
        }

    except Exception as e:
        logger.exception(f"Error during Instagram profile collection: {str(e)}")
        return {"status": "error", "error": str(e)}

@router.post("/refresh", response_model=Dict[str, Any])
async def refresh_instagram_post(
    refresh_request: InstagramRefreshRequest,
    request: Request
):
    """
    Refreshes (fetches and stores) the latest Instagram post data for a given user and post.
    This now uses the unified approach to fetch insights and comments embedded in the post.
    """
    try:
        # Get authenticated user_id from middleware or request
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "We need to know it's you to keep your content safe! Please log in again and let's get back to creating amazing things together."})
        
        logger.info(f"Refreshing Instagram post {refresh_request.post_id} for user {user_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {user_id}: {tokens_response.get('error')}")
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Your Instagram connection needs a quick refresh! No worries—this happens to the best of us. Let's reconnect and get you back to creating."}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {user_id}")
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Your Instagram connection got a little lost! Let's reconnect and get you back to sharing your amazing content with the world."}
            )

        # Get Instagram account data to extract the account ID
        account_response = await get_instagram_account(user_id)
        logger.info(f"DEBUG: Full account response for user {user_id}: {account_response}")
        
        if not account_response.get("success"):
            logger.error(f"Failed to get Instagram account for user {user_id}: {account_response.get('error')}")
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "We're having trouble finding your Instagram account details. No worries—let's reconnect and get you back to creating amazing content!"}
            )

        instagram_account_id = account_response.get("data", {}).get("account", {}).get("instagramAccountId")
        logger.info(f"DEBUG: Extracted Instagram account ID for user {user_id}: {instagram_account_id}")
        
        if not instagram_account_id:
            logger.error(f"No Instagram account ID found for user {user_id}")
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "We couldn't find your Instagram account ID. Let's reconnect your account and get you back to creating amazing content!"}
            )

        # Use the unified approach to fetch post with insights and comments
        logger.info(f"Fetching Instagram post data with insights and comments for post {refresh_request.post_id}")
        
        # Import the unified fetch functions
        from app.instagram_toolkit.unified_media_fetch import create_unified_post_structure, format_insights_data, format_comments_data
        from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
        from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
        
        # Fetch basic media data
        media_data = await fetch_media_by_id(refresh_request.post_id, access_token)
        
        if "error" in media_data:
            logger.error(f"Error fetching Instagram post {refresh_request.post_id}: {media_data['error']}")
            return JSONResponse(
                status_code=500,
                content={"status": "error", "error": "Your Instagram post is taking a moment to load. Thanks for your patience—great content is worth waiting for!"}
            )

        # Create unified post structure
        unified_post = create_unified_post_structure(media_data)
        
        # Fetch and embed insights
        post_id = media_data.get("id")
        if post_id:
            try:
                logger.info(f"Fetching insights for post {post_id}")
                insights_data = await fetch_post_insights(post_id, access_token)
                if "error" not in insights_data:
                    unified_post["insights"] = format_insights_data(insights_data)
                    logger.info(f"Added insights to refreshed post {post_id}")
                else:
                    logger.warning(f"Could not fetch insights for post {post_id}: {insights_data.get('error')}")

                # Fetch and embed comments
                logger.info(f"Fetching comments for post {post_id}")
                comments_response = await fetch_post_comments(post_id, access_token)
                if "error" not in comments_response and comments_response.get("data"):
                    unified_post["comments"] = format_comments_data(comments_response.get("data", []))
                    logger.info(f"Added {len(comments_response.get('data', []))} comments to refreshed post {post_id}")
                else:
                    logger.warning(f"Could not fetch comments for post {post_id}")
                    
            except Exception as e:
                logger.warning(f"Error fetching additional data for post {post_id}: {str(e)}")
                # Don't fail the entire request if insights/comments fail

        # Store the unified post using the new unified storage function
        logger.info(f"Storing unified Instagram post {refresh_request.post_id} in Convex")
        
        store_result = await store_unified_instagram_posts(
            user_id=user_id,
            instagram_account_id=str(instagram_account_id),
            posts=[unified_post]
        )
        
        if not store_result.get('success'):
            logger.error(f"Failed to store unified Instagram post: {store_result.get('error', {}).get('message')}")
            return JSONResponse(
                status_code=500,
                content={"status": "error", "error": "We're having a moment saving your Instagram post. No worries—your content is safe! Try refreshing and let's get back to creating."}
            )

        logger.info(f"Successfully refreshed Instagram post {refresh_request.post_id} for user {user_id}")
        return {
            "status": "success", 
            "message": "Instagram post refreshed with insights and comments",
            "post_id": refresh_request.post_id,
            "store_status": store_result.get("data", {})
        }
    except Exception as e:
        logger.error(f"Error refreshing Instagram post {refresh_request.post_id}: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "error": "Oops! Something unexpected happened while refreshing your Instagram post. Thanks for your patience—our team is on it! Keep creating amazing content."})

@router.post("/refresh-posts")
async def refresh_instagram_posts(payload: TaskPayload):
    """
    Refresh Instagram posts data only.
    
    This endpoint:
    1. Fetches all posts from Instagram API using fetch_media_data
    2. Stores posts in Convex database
    3. Updates pagination information
    
    Args:
        payload: Contains user_id and token_data with instagram_account_id
        
    Returns:
        Success response with posts refresh data
    """
    user_id = payload.user_id
    instagram_id = payload.token_data.get("instagram_account_id")
    
    if not instagram_id:
        logger.error(f"No Instagram account ID provided for user {user_id}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"status": "error", "error": "We need your Instagram account ID to help you analyze your content. Let's reconnect your account and get you back to creating amazing things!"}
        )

    try:
        logger.info(f"Starting Instagram posts refresh for user {user_id}, account {instagram_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {user_id}: {tokens_response.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "Your Instagram connection needs a quick refresh! No worries—this happens to the best of us. Let's reconnect and get you back to creating."}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "Your Instagram connection got a little lost! Let's reconnect and get you back to sharing your amazing content with the world."}
            )

        # Step 1: Fetch fresh media data from Instagram API
        logger.info(f"Fetching fresh Instagram media data for user {user_id}")
        media_data = await fetch_media_data(access_token)
        
        if 'error' in media_data:
            logger.error(f"Error fetching Instagram media: {media_data['error']}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"}
            )
        
        posts = media_data.get("data", [])
        logger.info(f"Fetched {len(posts)} posts from Instagram API for user {user_id}")
        
        if not posts:
            logger.warning(f"No Instagram posts found for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"status": "error", "error": "No Instagram posts found yet—but that just means you're ahead of the curve! Keep creating amazing content and we'll be here when you're ready to analyze it."}
            )

        # Step 2: Use refresh function to get posts with insights and comments (no queue)
        logger.info(f"Processing {len(posts)} posts with refresh function for user {user_id}")
        
        # Import the refresh function
        from app.instagram_toolkit.refresh_instagram import refresh_instagram
        
        # Use the refresh function which handles insights and comments without queue
        refresh_result = await refresh_instagram(
            user_id=user_id,
            access_token=access_token,
            instagram_account_id=instagram_id,
            limit=len(posts)  # Process all posts
        )
        
        if not refresh_result.get('success'):
            logger.error(f"Failed to refresh Instagram data: {refresh_result.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Your Instagram data is taking a little longer than expected to load. Thanks for your patience—great things take time! Keep creating while we work on this."}
            )
        
        processed_count = refresh_result.get('processed', 0)
        logger.info(f"Successfully processed {processed_count} posts with refresh function for user {user_id}")

        # Return success response with the posts refresh data
        return {
            "status": "success",
            "posts_refreshed": processed_count,
            "message": f"Successfully refreshed {processed_count} posts with insights and comments"
        }

    except Exception as e:
        logger.exception(f"Error during Instagram posts refresh: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": "Oops! Something unexpected happened while refreshing your Instagram posts. Thanks for your patience—our team is on it! Keep creating amazing content."}
        )

@router.post("/refresh-tracker")
async def refresh_instagram_tracker(payload: TaskPayload):
    """
    Refresh Instagram tracker analysis only.
    
    This endpoint:
    1. Fetches all posts from Instagram API using fetch_media_data
    2. Processes posts data into activity data for analysis
    3. Runs instagram_activity agent to generate tracker analysis
    4. Stores tracker analysis in Convex
    
    Args:
        payload: Contains user_id and token_data with instagram_account_id
        
    Returns:
        Success response with tracker analysis data
    """
    user_id = payload.user_id
    instagram_id = payload.token_data.get("instagram_account_id")
    
    if not instagram_id:
        logger.error(f"No Instagram account ID provided for user {user_id}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"status": "error", "error": "We need your Instagram account ID to help you analyze your content. Let's reconnect your account and get you back to creating amazing things!"}
        )

    try:
        logger.info(f"Starting Instagram tracker refresh for user {user_id}, account {instagram_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {user_id}: {tokens_response.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "Your Instagram connection needs a quick refresh! No worries—this happens to the best of us. Let's reconnect and get you back to creating."}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "Your Instagram connection got a little lost! Let's reconnect and get you back to sharing your amazing content with the world."}
            )

        # Step 1: Fetch fresh media data from Instagram API
        logger.info(f"Fetching fresh Instagram media data for user {user_id}")
        media_data = await fetch_media_data(access_token)
        
        if 'error' in media_data:
            logger.error(f"Error fetching Instagram media: {media_data['error']}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"}
            )
        
        posts = media_data.get("data", [])
        logger.info(f"Fetched {len(posts)} posts from Instagram API for user {user_id}")
        
        if not posts:
            logger.warning(f"No Instagram posts found for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"status": "error", "error": "No Instagram posts found yet—but that just means you're ahead of the curve! Keep creating amazing content and we'll be here when you're ready to analyze it."}
            )

        # Step 2: Process posts data into activity data for analysis
        logger.info(f"Processing {len(posts)} posts into activity data for user {user_id}")
        
        from app.instagram_toolkit.utils.activity_processor import process_instagram_activity_data
        
        # Process posts into activity data using the utility function
        activity_data = process_instagram_activity_data(posts, user_id)
        
        logger.info(f"Processed activity data for user {user_id}: {len(posts)} posts, {len(activity_data.get('recent_posts', []))} recent posts")

        # Step 3: Run instagram_activity agent to generate tracker analysis
        logger.info(f"Running Instagram activity analysis for user {user_id}")
        
        # Import the instagram_activity agent
        from app.agents.instagram.instagram_activity import analyze_instagram_activity
        
        # Run the activity analysis with processed data
        analysis_result = await analyze_instagram_activity(activity_data)
        
        if not analysis_result:
            logger.error(f"Instagram activity analysis failed for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Your Instagram analysis is taking a moment to process. Thanks for your patience—great insights are worth waiting for! Keep creating while we work on this."}
            )
        
        logger.info(f"Successfully generated activity analysis for user {user_id}")

        # Step 4: Store tracker analysis in Convex
        tracker_store_result = await store_instagram_tracker_analysis(
            user_id=user_id,
            instagram_account_id=instagram_id,
            analysis=analysis_result
        )
        
        if not tracker_store_result.get('success'):
            logger.warning(f"Failed to store tracker analysis: {tracker_store_result.get('error', {}).get('message')}")
            # Don't fail the request if storage fails, just log it
        else:
            logger.info(f"Successfully stored tracker analysis for user {user_id}")

        # Return success response with the analysis data
        return {
            "status": "success",
            "data": analysis_result,
            "message": f"Successfully generated fresh tracker analysis"
        }

    except Exception as e:
        logger.exception(f"Error during Instagram tracker refresh: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": "Oops! Something unexpected happened while refreshing your Instagram tracker. Thanks for your patience—our team is on it! Keep creating amazing content."}
        )

@router.post("/analyze", response_model=Dict[str, Any])
async def analyze_instagram_post_endpoint(
    request: PostAnalysisRequest = Body(...)
):
    """
    Analyze an Instagram post and return insights.
    
    Args:
        request: Contains post ID, user ID, and optional format parameter
        
    Returns:
        Analysis of the Instagram post in requested format
    """
    try:
        # Debug logging to see what we're receiving
        logger.info(f"🔍 RAW REQUEST DATA:")
        logger.info(f"   - post_id: {request.post_id}")
        logger.info(f"   - user_id: {request.user_id}")
        logger.info(f"   - format: {request.format}")
        logger.info(f"   - format type: {type(request.format)}")
        
        # Use the runner's analyze_post function to handle the analysis
        analysis = await analyze_post(
            post_id=request.post_id,
            user_id=request.user_id
        )
        
        # Check for errors in the analysis result
        if 'error' in analysis:
            logger.error(f"Error analyzing post {request.post_id}: {analysis['error']}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Your Instagram post analysis is taking a moment to process. Thanks for your patience—great insights are worth waiting for! Keep creating while we work on this."
            )
        
        # Extract and convert the MediaDataAnalysis model to dictionary
        analysis_model = analysis.get('analysis')
        if analysis_model is not None:
            if hasattr(analysis_model, 'model_dump'):
                # Convert Pydantic model to dictionary
                analysis_data = analysis_model.model_dump()
            elif hasattr(analysis_model, 'dict'):
                # Fallback for older Pydantic versions
                analysis_data = analysis_model.dict()
            else:
                # If it's already a dict or other type
                analysis_data = analysis_model if isinstance(analysis_model, dict) else {}
        else:
            analysis_data = {}
        
        logger.info(f"DEBUG: Request format: {request.format}")
        
        # Prepare response based on requested format (following YouTube pattern)
        response_data = {"status": "success", "data": analysis_data}
        
        if request.format == "markdown":
            # Convert to markdown format
            markdown_content = clean_instagram_post_insights(analysis_data)
            response_data["data"] = {"markdown": markdown_content}
        elif request.format == "both":
            # Return both formats
            markdown_content = clean_instagram_post_insights(analysis_data)
            response_data["data"] = {
                "json": analysis_data,
                "markdown": markdown_content
            }
        # Default is JSON format (already set above)
        
        return response_data
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.exception(f"Unexpected error analyzing Instagram post {request.post_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Oops! Something unexpected happened while analyzing your Instagram post. Thanks for your patience—our team is on it! Keep creating amazing content."
        )

@router.post("/analytics", response_model=Dict[str, Any])
async def get_instagram_analytics(request: AnalyticsRequest = Body(...)):
    """
    Fetches and analyzes Instagram data for the specified user.
    The function retrieves access token from Convex, fetches Instagram data, then runs analysis.
    
    Args:
        request: Contains user ID for authentication and optional format parameter
        
    Returns:
        Analysis results from Instagram agent in requested format
    """
    try:
        # Use the runner's user_analytics function to handle the analysis
        analysis = await user_analytics(request.user_id)
        
        # Check for errors in the analysis result
        if 'error' in analysis:
            logger.error(f"Error analyzing user {request.user_id}: {analysis['error']}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Your Instagram analytics are taking a moment to process. Thanks for your patience—great insights are worth waiting for! Keep creating while we work on this."
            )
        
        # Extract the analysis data (should already be a dict from user_analytics)
        analysis_data = analysis.get('analysis', {})
        logger.debug(f"Activity analysis data: {analysis_data}")
        
        # Prepare response based on requested format (following YouTube pattern)
        response_data = {"status": "success", "data": analysis_data}
        
        if request.format == "markdown":
            # Convert to markdown format
            markdown_content = clean_instagram_activity_insights(analysis_data)
            response_data["data"] = {"markdown": markdown_content}
        elif request.format == "both":
            # Return both formats
            markdown_content = clean_instagram_activity_insights(analysis_data)
            response_data["data"] = {
                "json": analysis_data,
                "markdown": markdown_content
            }
        # Default is JSON format (already set above)
        
        return response_data
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.exception(f"Unexpected error analyzing Instagram user {request.user_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Oops! Something unexpected happened while analyzing your Instagram analytics. Thanks for your patience—our team is on it! Keep creating amazing content."
        )

@router.post("/account-insights", response_model=Dict[str, Any])
async def get_account_insights(
    request: AccountInsightsRequest,
    request_obj: Request
):
    """
    Analyze an Instagram account and generate insights about content performance,
    trends, and optimization opportunities.
    
    This endpoint requires a valid instagram_account_id and leverages the batch analysis 
    functionality to provide insights for that specific account.
    
    Args:
        request: The request payload containing user ID, account ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: Account insights organized by category
            - error: Error message if status is "error"
    """
    try:
        # Validate that we have both user_id and instagram_account_id
        if not request.user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="We need your user ID to generate insights for your Instagram content. Thanks for being here—let's get you set up!"
            )
        
        if not request.instagram_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="We need your Instagram account connected to generate insights for your amazing content. Let's connect your account and get you back to creating!"
            )
        
        logger.info(f"Generating insights for Instagram account {request.instagram_account_id} (user: {request.user_id})")
        
        # Import the batch analysis function from the separate file
        from app.routes.instagram_batch_analysis import batch_analyze_instagram_posts, BatchAnalysisRequest
        
        # Create a batch analysis request with the same parameters
        batch_request = BatchAnalysisRequest(
            user_id=request.user_id,
            instagram_account_id=request.instagram_account_id,
            max_posts=request.max_posts,
            include_stories=request.include_stories,
            include_comments=request.include_comments,
            force_refresh=request.force_refresh
        )
        
        # Use the existing batch analysis logic
        result = await batch_analyze_instagram_posts(batch_request, request_obj)
        
        # Handle the case where batch analysis returns a JSONResponse (error case)
        if hasattr(result, 'status_code'):
            # It's a JSONResponse object, return it directly 
            return result
        
        # If we get here, result should be a dict with the analysis data
        logger.info(f"Successfully generated account insights for Instagram account {request.instagram_account_id}")
        
        # Return the result (which should already be in the correct format)
        return result
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.exception(f"Unexpected error generating Instagram account insights: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Oops! Something unexpected happened while generating your Instagram insights. Thanks for your patience—our team is on it! Keep creating amazing content."
        )

@router.post("/webhook/subscribe", response_model=Dict[str, Any])
async def subscribe_instagram_webhooks(
    request: Request,
    webhook_fields: List[str] = Body(..., description="List of webhook fields to subscribe to")
):
    """
    Subscribe to Instagram webhooks for the authenticated user.
    
    Available fields: comments, live_comments, mentions, message_echoes, 
    message_reactions, messages, messaging_handover, messaging_optins,
    messaging_postbacks, messaging_referral, messaging_seen, standby
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "We need to know it's you to keep your content safe! Please log in again and let's get back to creating amazing things together."})
        
        logger.info(f"Subscribing to Instagram webhooks for user {user_id} with fields: {webhook_fields}")
        
        # Get Instagram tokens and account info
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {user_id}")
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Your Instagram connection needs a quick refresh! No worries—this happens to the best of us. Let's reconnect and get you back to creating."}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "No Instagram access token found"}
            )

        # Get Instagram account data
        account_response = await get_instagram_account(user_id)
        if not account_response.get("success"):
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "Failed to get Instagram account data"}
            )

        instagram_account_id = account_response.get("data", {}).get("account", {}).get("instagramAccountId")
        if not instagram_account_id:
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "No Instagram account ID found"}
            )

        # Subscribe to webhooks
        result = await subscribe_to_webhooks(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            access_token=access_token,
            fields=webhook_fields
        )
        
        if result.get("success"):
            return {
                "status": "success",
                "message": result.get("message"),
                "subscribed_fields": result.get("subscribed_fields")
            }
        else:
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": result.get("error")}
            )
            
    except Exception as e:
        logger.exception(f"Error subscribing to Instagram webhooks: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "error": "Oops! Something unexpected happened while setting up your Instagram webhooks. Thanks for your patience—our team is on it! Keep creating amazing content."})

@router.post("/webhook/unsubscribe", response_model=Dict[str, Any])
async def unsubscribe_instagram_webhooks(request: Request):
    """
    Unsubscribe from all Instagram webhooks for the authenticated user.
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "We need to know it's you to keep your content safe! Please log in again and let's get back to creating amazing things together."})
        
        logger.info(f"Unsubscribing from Instagram webhooks for user {user_id}")
        
        # Get Instagram tokens and account info
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Your Instagram connection needs a quick refresh! No worries—this happens to the best of us. Let's reconnect and get you back to creating."}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "No Instagram access token found"}
            )

        # Get Instagram account data
        account_response = await get_instagram_account(user_id)
        if not account_response.get("success"):
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "Failed to get Instagram account data"}
            )

        instagram_account_id = account_response.get("data", {}).get("account", {}).get("instagramAccountId")
        if not instagram_account_id:
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "No Instagram account ID found"}
            )

        # Unsubscribe from webhooks
        result = await unsubscribe_from_webhooks(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            access_token=access_token
        )
        
        if result.get("success"):
            return {
                "status": "success",
                "message": result.get("message")
            }
        else:
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": result.get("error")}
            )
            
    except Exception as e:
        logger.exception(f"Error unsubscribing from Instagram webhooks: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "error": "Oops! Something unexpected happened while unsubscribing from Instagram webhooks. Thanks for your patience—our team is on it! Keep creating amazing content."})

@router.get("/webhook/status", response_model=Dict[str, Any])
async def get_instagram_webhook_status(request: Request):
    """
    Get the current Instagram webhook subscription status for the authenticated user.
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "Authentication required"})
        
        logger.info(f"Getting Instagram webhook status for user {user_id}")
        
        # Get Instagram account data
        account_response = await get_instagram_account(user_id)
        if not account_response.get("success"):
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "Failed to get Instagram account data"}
            )

        instagram_account_id = account_response.get("data", {}).get("account", {}).get("instagramAccountId")
        if not instagram_account_id:
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "No Instagram account ID found"}
            )

        # Get subscription status from Convex
        convex_subscription = await get_webhook_subscription(user_id, instagram_account_id)
        
        # Also get status from Instagram API if we have a token
        instagram_api_status = None
        try:
            tokens_response = await get_instagram_tokens(user_id)
            if tokens_response.get("success"):
                access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
                if access_token:
                    api_result = await get_webhook_subscription_status(instagram_account_id, access_token)
                    if api_result.get("success"):
                        instagram_api_status = api_result.get("data")
        except Exception as e:
            logger.warning(f"Could not get Instagram API webhook status: {e}")
        
        return {
            "status": "success",
            "convex_subscription": convex_subscription.get("data"),
            "instagram_api_status": instagram_api_status
        }
            
    except Exception as e:
        logger.exception(f"Error getting Instagram webhook status: {str(e)}")
        return JSONResponse(status_code=500, content={"status": "error", "error": "Oops! Something unexpected happened while checking your Instagram webhook status. Thanks for your patience—our team is on it! Keep creating amazing content."})

@router.get("/webhook/engagement-summary", response_model=Dict[str, Any])
async def get_instagram_webhook_engagement_summary(
    request: Request,
    days: int = Query(7, description="Number of days to look back for engagement data")
):
    """
    Get engagement summary from Instagram webhook data including comments, messages, and story insights.
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "Authentication required"})
        
        # Get user's Instagram accounts
        accounts_result = await get_instagram_accounts(user_id)
        if not accounts_result.get("success") or not accounts_result.get("data"):
            return JSONResponse(
                status_code=404,
                content={"success": False, "error": "No Instagram accounts found"}
            )
        
        # Use the first account (or you could accept account_id as parameter)
        instagram_account_id = accounts_result["data"][0]["instagramAccountId"]
        
        # Get engagement summary
        summary_result = await get_webhook_engagement_summary(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            days=days
        )
        
        if summary_result.get("success"):
            return {
                "success": True,
                "data": summary_result["data"],
                "message": f"Retrieved engagement summary for {days} days"
            }
        else:
            return JSONResponse(
                status_code=500,
                content={"success": False, "error": "Your Instagram engagement summary is taking a moment to load. Thanks for your patience—great insights are worth waiting for!"}
            )
            
    except Exception as e:
        logger.exception(f"Error getting webhook engagement summary: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Oops! Something unexpected happened while getting your Instagram engagement summary. Thanks for your patience—our team is on it! Keep creating amazing content."}
        )

@router.get("/story-insights", response_model=Dict[str, Any])
async def get_instagram_story_insights_endpoint(
    request: Request,
    media_id: Optional[str] = Query(None, description="Specific story media ID"),
    limit: int = Query(20, description="Number of insights to retrieve")
):
    """
    Get Instagram story insights from webhook data.
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "Authentication required"})
        
        # Get user's Instagram accounts
        accounts_result = await get_instagram_accounts(user_id)
        if not accounts_result.get("success") or not accounts_result.get("data"):
            return JSONResponse(
                status_code=404,
                content={"success": False, "error": "No Instagram accounts found"}
            )
        
        instagram_account_id = accounts_result["data"][0]["instagramAccountId"]
        
        # Get story insights
        insights_result = await get_instagram_story_insights(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            media_id=media_id,
            limit=limit
        )
        
        if insights_result.get("success"):
            return {
                "success": True,
                "data": insights_result["data"],
                "message": f"Retrieved {len(insights_result['data'])} story insights"
            }
        else:
            return JSONResponse(
                status_code=500,
                content={"success": False, "error": "Your Instagram story insights are taking a moment to load. Thanks for your patience—great insights are worth waiting for!"}
            )
            
    except Exception as e:
        logger.exception(f"Error getting story insights: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Oops! Something unexpected happened while getting your Instagram story insights. Thanks for your patience—our team is on it! Keep creating amazing content."}
        )

@router.get("/posts/recent-comments", response_model=Dict[str, Any])
async def get_posts_with_recent_comments(
    request: Request,
    limit: int = Query(10, description="Number of posts to retrieve")
):
    """
    Get Instagram posts with recent comment activity from webhooks.
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            return JSONResponse(status_code=401, content={"status": "error", "error": "Authentication required"})
        
        # Get user's Instagram accounts
        accounts_result = await get_instagram_accounts(user_id)
        if not accounts_result.get("success") or not accounts_result.get("data"):
            return JSONResponse(
                status_code=404,
                content={"success": False, "error": "No Instagram accounts found"}
            )
        
        instagram_account_id = accounts_result["data"][0]["instagramAccountId"]
        
        # Get posts with recent comments (this would be a new Convex query)
        posts_result = await get_instagram_posts_by_user_id(
            user_id=user_id,
            limit=limit
        )
        
        if posts_result.get("success"):
            # Filter posts that have comments and sort by recent activity
            posts_with_comments = []
            for post in posts_result["data"]:
                if post.get("data", {}).get("comments_count", 0) > 0:
                    comments = post.get("data", {}).get("comments", [])
                    if comments:
                        # Add most recent comment timestamp
                        most_recent = max(c.get("timestamp", 0) for c in comments)
                        post["mostRecentCommentTime"] = most_recent
                        posts_with_comments.append(post)
            
            # Sort by most recent comment activity
            posts_with_comments.sort(key=lambda x: x.get("mostRecentCommentTime", 0), reverse=True)
            
            return {
                "success": True,
                "data": posts_with_comments[:limit],
                "message": f"Retrieved {len(posts_with_comments)} posts with recent comments"
            }
        else:
            return JSONResponse(
                status_code=500,
                content={"success": False, "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"}
            )
            
    except Exception as e:
        logger.exception(f"Error getting posts with recent comments: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Oops! Something unexpected happened while getting your Instagram posts with recent comments. Thanks for your patience—our team is on it! Keep creating amazing content."}
        )

@router.post("/fetch-next-page")
async def fetch_next_instagram_page(request: Request):
    """
    Fetch next page of Instagram posts using the next URL for lazy loading.
    This endpoint is called when user clicks "Load More" in the frontend.
    """
    try:
        body = await request.json()
        user_id = body.get("userId")
        instagram_account_id = body.get("instagramAccountId")
        
        if not user_id or not instagram_account_id:
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "We need your user ID and Instagram account to load more posts. Thanks for being here—let's get you set up!"}
            )
        
        # Get pagination info from Convex first
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{CONVEX_HTTP_URL}/api/instagram/pagination/{user_id}/{instagram_account_id}"
            )
            if response.status_code == 200:
                response_data = response.json()
                pagination_data = response_data.get("data")
            else:
                pagination_data = None
        
        # Always move posts from queue to main, even if no nextUrl
        # Only fetch new posts if nextUrl is present
        next_url = pagination_data.get("nextUrl") if pagination_data else None
        
        logger.info(f"[fetch_next_instagram_page] Starting fetch for user {user_id}, account {instagram_account_id}")
        
        # Get access token for this account
        logger.info(f"[fetch_next_instagram_page] Getting account data from Convex...")
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{CONVEX_HTTP_URL}/api/users/{user_id}/instagram/account"
            )
            if response.status_code == 200:
                response_data = response.json()
                logger.info(f"[fetch_next_instagram_page] Raw Convex response: {response_data}")
                # Try both direct and nested 'data' keys
                account_data = response_data.get("data") or response_data
                logger.info(f"[fetch_next_instagram_page] Parsed account_data: {account_data}")
            else:
                account_data = {}
                logger.warning(f"[fetch_next_instagram_page] Failed to get account data: {response.status_code}")
        
        # Robustly extract access token - handle both direct and nested structures
        access_token = None
        if account_data:
            # Try direct token access
            if "token" in account_data and "accessToken" in account_data["token"]:
                access_token = account_data["token"]["accessToken"]
            # Try nested account.token access
            elif "account" in account_data and "token" in account_data["account"] and "accessToken" in account_data["account"]["token"]:
                access_token = account_data["account"]["token"]["accessToken"]
        if not access_token:
            logger.error(f"[fetch_next_instagram_page] No access token found in account data: {account_data}")
            return JSONResponse(
                status_code=404,
                content={"success": False, "error": "Your Instagram connection got a little lost! Let's reconnect and get you back to sharing your amazing content with the world."}
            )
        logger.info(f"[fetch_next_instagram_page] Access token retrieved successfully")
        
        # Step 1: Move posts from queue to main table (ALWAYS do this)
        logger.info(f"[fetch_next_instagram_page] Moving posts from queue to main table...")
        
        # Call the move queue mutation directly
        async with httpx.AsyncClient() as client:
            move_response = await client.post(
                f"{CONVEX_HTTP_URL}/api/instagram/move-queue-to-main",
                json={
                    "userId": user_id,
                    "instagramAccountId": instagram_account_id
                }
            )
            
            if move_response.status_code == 200:
                move_data = move_response.json()
                moved_count = move_data.get("data", {}).get("movedCount", 0)
                logger.info(f"[fetch_next_instagram_page] Moved {moved_count} posts from queue to main table")
            else:
                logger.warning(f"[fetch_next_instagram_page] Failed to move queue posts: {move_response.status_code}")
                moved_count = 0
        
        # Step 2: Fetch new posts only if nextUrl exists
        posts_data = []
        paging_info = {}
        
        if next_url:
            logger.info(f"[fetch_next_instagram_page] Fetching next page from Instagram...")
            from app.instagram_toolkit.fetch_media_data import fetch_instagram_posts_with_next_url
            
            response_data = await fetch_instagram_posts_with_next_url(next_url)
            posts_data = response_data.get("data", [])
            paging_info = response_data.get("paging", {})
            
            logger.info(f"[fetch_next_instagram_page] Fetched {len(posts_data)} posts from next page")
        else:
            logger.info(f"[fetch_next_instagram_page] No next URL available, skipping fetch of new posts")
        
        # Step 3: Prepare posts for queue (only if we fetched new posts)
        posts_for_queue = []
        if posts_data:
            for post in posts_data:
                # Determine media type
                media_type = post.get("media_type", "IMAGE")
                if media_type == "VIDEO" and "/reel/" in post.get("permalink", ""):
                    media_type = "REELS"
                
                posts_for_queue.append({
                    "postId": post["id"],
                    "mediaType": media_type,
                    "data": post,
                    "analysis": None,
                    "analysisMarkdown": None,
                })
        
        from app.convex_toolkit.api.insta_convex import store_unified_instagram_posts
        
        # Step 4: Convert new posts to unified format and add to queue (only if we have new posts)
        unified_posts = []
        if posts_data:
            for post in posts_data:
                # Convert Instagram timestamp to Unix timestamp
                timestamp = post.get("timestamp")
                if isinstance(timestamp, str):
                    # Parse ISO 8601 timestamp to Unix timestamp
                    from datetime import datetime
                    try:
                        dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                        unix_timestamp = int(dt.timestamp() * 1000)  # Convert to milliseconds
                    except ValueError:
                        unix_timestamp = int(time.time() * 1000)
                elif isinstance(timestamp, (int, float)):
                    unix_timestamp = int(timestamp * 1000) if timestamp < 1e12 else int(timestamp)
                else:
                    unix_timestamp = int(time.time() * 1000)
                
                # Create unified post structure
                unified_post = {
                    "id": post.get("id", ""),
                    "caption": post.get("caption", ""),
                    "media_type": post.get("media_type", "IMAGE").upper(),  # Ensure uppercase to match union
                    "media_url": post.get("media_url", ""),
                    "permalink": post.get("permalink", ""),
                    "timestamp": unix_timestamp,  # Use converted Unix timestamp
                    "username": post.get("username", ""),
                    "like_count": post.get("like_count"),
                    "comments_count": post.get("comments_count"),
                    "thumbnail_url": post.get("thumbnail_url"),
                    "children": post.get("children", {}).get("data") if post.get("children") else None
                }
                unified_posts.append(unified_post)
            
            # Add new posts to queue
            logger.info(f"[fetch_next_instagram_page] Adding {len(unified_posts)} new posts to queue...")
            store_result = await store_unified_instagram_posts(
                user_id=user_id,
                instagram_account_id=instagram_account_id,
                posts=unified_posts,
                use_queue=True,  # Add to queue
                move_to_main=False  # Don't move to main yet
            )
        else:
            store_result = {"success": True, "data": {"processed": 0, "queueIds": []}}
        
        # Log the store result to debug
        logger.info(f"[fetch_next_instagram_page] Store result: {store_result}")
        if store_result.get("success"):
            data = store_result.get("data", {})
            logger.info(f"[fetch_next_instagram_page] Store data: {data}")
            processed = data.get("processed", 0)
            queue_ids = data.get("queueIds", [])
            logger.info(f"[fetch_next_instagram_page] Processed: {processed}, Queue IDs: {len(queue_ids) if queue_ids else 0}")
        else:
            logger.error(f"[fetch_next_instagram_page] Failed to store posts: {store_result.get('error')}")

        # --- FIXED LOGIC STARTS HERE ---
        # Get the actual count of posts in the main table
        logger.info(f"[fetch_next_instagram_page] Getting actual count of posts in main table...")
        async with httpx.AsyncClient() as client:
            main_posts_response = await client.get(
                f"{CONVEX_HTTP_URL}/api/users/{user_id}/instagram/posts/all"
            )
            
            if main_posts_response.status_code == 200:
                main_posts_data = main_posts_response.json()
                main_posts = main_posts_data.get("data", [])
                actual_main_count = len(main_posts)
                logger.info(f"[fetch_next_instagram_page] Actual posts in main table: {actual_main_count}")
            else:
                logger.warning(f"[fetch_next_instagram_page] Failed to get main posts count: {main_posts_response.status_code}")
                actual_main_count = 0
        
        # Calculate new total: actual main count + newly fetched posts
        new_total = actual_main_count + len(posts_data)
        logger.info(f"[fetch_next_instagram_page] New total: {actual_main_count} (main) + {len(posts_data)} (new) = {new_total}")

        # Check if the queue is now empty (after move)
        # We'll fetch the queue count from Convex using the dedicated function
        from app.convex_toolkit.api.insta_convex import get_instagram_queue_status
        
        # Add retry logic with delay to ensure posts are committed to database
        queue_count = 0
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Add a small delay on retries to allow for database commit
                if attempt > 0:
                    await asyncio.sleep(0.5 * attempt)  # Progressive delay: 0.5s, 1s, 1.5s
                
                queue_status_result = await get_instagram_queue_status(user_id, instagram_account_id)
                if queue_status_result.get("success"):
                    queue_count = queue_status_result.get("data", {}).get("queueCount", 0)
                    logger.info(f"[fetch_next_instagram_page] Queue status (attempt {attempt + 1}): {queue_count} posts in queue")
                    
                    # If we got a non-zero count, we can break early
                    if queue_count > 0:
                        break
                else:
                    logger.error(f"[fetch_next_instagram_page] Failed to get queue status (attempt {attempt + 1}): {queue_status_result.get('error')}")
            except Exception as e:
                logger.error(f"[fetch_next_instagram_page] Exception getting queue status (attempt {attempt + 1}): {str(e)}")
        
        if queue_count == 0 and max_retries > 1:
            logger.warning(f"[fetch_next_instagram_page] Queue count is 0 after {max_retries} attempts - posts may not have been committed yet")

        # Determine if there are more posts:
        has_next_url = bool(paging_info.get("next"))
        fetched_posts = len(posts_data) > 0

        # Debug logging for queue and pagination logic
        logger.info(f"[fetch_next_instagram_page] DEBUG - has_next_url: {has_next_url}")
        logger.info(f"[fetch_next_instagram_page] DEBUG - fetched_posts: {fetched_posts} (len: {len(posts_data)})")
        logger.info(f"[fetch_next_instagram_page] DEBUG - queue_count: {queue_count}")
        logger.info(f"[fetch_next_instagram_page] DEBUG - moved_count: {moved_count}")
        logger.info(f"[fetch_next_instagram_page] DEBUG - new_total: {new_total}")
        logger.info(f"[fetch_next_instagram_page] DEBUG - actual_main_count: {actual_main_count}")

        # FIXED LOGIC: Show "Load More" button if there are posts in queue OR if there's a next URL
        if queue_count > 0 or has_next_url:
            has_more = True
            logger.info(f"[fetch_next_instagram_page] Setting has_more=True (queue_count: {queue_count}, has_next_url: {has_next_url})")
        else:
            has_more = False
            logger.info(f"[fetch_next_instagram_page] Setting has_more=False (no posts in queue and no next URL)")

        # Update pagination in instagramAccounts table using the dedicated function
        from app.convex_toolkit.api.insta_convex import update_instagram_account_pagination
        pagination_result = await update_instagram_account_pagination(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            next_url=paging_info.get("next"),
            has_more_posts=has_more,
            total_posts_fetched=new_total
        )
        if pagination_result.get("success"):
            logger.info(f"[fetch_next_instagram_page] Successfully updated pagination for user {user_id}")
            logger.info(f"[fetch_next_instagram_page] Updated pagination - has_more: {has_more}, total_posts_fetched: {new_total}")
        else:
            logger.error(f"[fetch_next_instagram_page] Failed to update pagination: {pagination_result.get('error')}")
            logger.error(f"[fetch_next_instagram_page] Pagination update failed - has_more: {has_more}, total_posts_fetched: {new_total}")
        # --- FIXED LOGIC ENDS HERE ---

        processed_count = store_result.get("data", {}).get("processed", 0)
        logger.info(f"[fetch_next_instagram_page] Successfully processed {len(posts_data)} posts")
        
        return JSONResponse(
            content={
                "success": True,
                "message": "Next page fetched successfully",
                "posts_queued": len(posts_data),
                "posts_moved": moved_count,
                "has_more": has_more,
                "total_posts_fetched": new_total
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"[fetch_next_instagram_page] Exception occurred: {str(e)}")
        import traceback
        logger.error(f"[fetch_next_instagram_page] Full traceback: {traceback.format_exc()}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"}
        )

@router.post("/refresh-demographics")
async def refresh_instagram_demographics_route(
    payload: RefreshDemographicsRequest
):
    """
    Refresh only Instagram profile data and profile insights for a user.
    Calls backend toolkit to update Convex with latest demographics.
    """
    try:
        tokens_response = await get_instagram_tokens(payload.user_id)
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            raise HTTPException(status_code=401, detail="No Instagram access token found. Please reconnect your account.")
        result = await refresh_instagram_demographics(
            user_id=payload.user_id,
            access_token=access_token,
            expires_at=payload.expires_at or 0,
            scope=payload.scope if payload.scope is not None else []
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error refreshing Instagram demographics: {str(e)}")