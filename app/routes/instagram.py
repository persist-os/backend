from fastapi import APIRouter, Request, HTTPException, status, Body, Query
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_profile_insights import fetch_profile_insights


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
    get_instagram_posts_by_user_id,
    patch_instagram_account_fields,
    patch_instagram_post_fields,
    get_instagram_queue_status,
    get_instagram_account_pagination,
    get_existing_post_ids
)
import logging
import asyncio
import json
import time
from fastapi.responses import JSONResponse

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
from app.utility.task_enqueue import enqueue_instagram_profile_insights_task, enqueue_instagram_post_insights_task, enqueue_instagram_posts_batch_insights_task
from app.instagram_toolkit.queue_posts_pagination import fetch_and_update_pagination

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
    # New fields for manual selection
    selection_mode: Optional[str] = Field("auto", description="Selection mode: 'auto' or 'manual'")
    selected_post_ids: Optional[List[str]] = Field([], description="List of post IDs for manual selection")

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

class PatchProfileInsightsPayload(BaseModel):
    user_id: str
    instagram_account_id: str
    access_token: str

class PatchPostInsightsPayload(BaseModel):
    user_id: str
    instagram_account_id: str
    post_id: str
    access_token: str
    media_type: Optional[str] = None  # Media type for optimized metrics

class PatchPostInsightsQueuePayload(BaseModel):
    user_id: str
    instagram_account_id: str
    post_id: str
    access_token: str
    media_type: Optional[str] = None  # Media type for optimized metrics

class PatchPostsBatchInsightsPayload(BaseModel):
    user_id: str
    instagram_account_id: str
    post_ids: List[str]
    access_token: str
    media_types: Optional[Dict[str, str]] = None  # Dict mapping post_id to media_type for optimized metrics
    enqueued_at: Optional[str] = None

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

        # Step 2: Prepare token data (following working script pattern)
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

        # Step 3: Store Instagram account data (following working script pattern)
        logger.info(f"Storing Instagram account data for user_id={user_id}")
        
        # Monitor storage operation performance
        storage_timer = PerformanceTimer("Instagram account data storage")
        store_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=profile_data.get("username") or "",
            token_data=token_data
        )
        storage_timer.end()
        
        if not store_result.get("success"):
            logger.error(f"Failed to store Instagram account data: {store_result.get('error')}")
            return {"status": "error", "error": "We're having a moment saving your Instagram account data. No worries—your content is safe! Try refreshing and let's get back to creating."}

        logger.info("✅ Instagram account data stored successfully")
        logger.info(f"   • Status: {store_result.get('status')}")
        logger.info(f"   • Account ID: {store_result.get('instagramAccountId')}")

        # Step 4: Fire-and-forget Cloud Task to fetch and patch profile insights
        logger.info(f"Enqueueing fire-and-forget Cloud Task for profile insights for user_id={user_id}")
        
        # Enqueue Cloud Task directly (not FastAPI background task)
        profile_task_result = enqueue_instagram_profile_insights_task(
            user_id=user_id,
            instagram_account_id=instagram_id,
            access_token=access_token
        )
        
        if profile_task_result.get("success"):
            logger.info(f"✅ Profile insights Cloud Task enqueued: {profile_task_result.get('task_id')}")
        else:
            logger.error(f"Failed to enqueue profile insights Cloud Task: {profile_task_result.get('error')}")
            # Don't fail the entire request, just log the error

        # Step 5: Fetch initial 25 posts (same as working script)
        logger.info(f"Fetching initial 25 posts for user_id={user_id}")
        
        # Use a modified approach that stores raw posts first, then enqueues background tasks
        from app.instagram_toolkit.fetch_media_data import fetch_media_data
        
        # Monitor media fetch performance
        media_fetch_timer = PerformanceTimer("Instagram media fetch")
        media_response = await fetch_media_data(access_token)
        media_fetch_timer.end()
        
        if not media_response or not isinstance(media_response, dict):
            logger.error(f"Failed to fetch Instagram media data: {media_response}")
            return {"status": "error", "error": "Your Instagram data is taking a little longer than expected to load. Thanks for your patience—great things take time! Keep creating while we work on this."}
        
        posts_data = media_response.get("data", [])
        # Apply limit of 25 posts (same as working script)
        if len(posts_data) > 25:
            posts_data = posts_data[:25]
        
        if not posts_data:
            logger.info("No Instagram posts found")
            return {
                "status": "success",
                "user_data": profile_data,
                "message": "No Instagram posts found yet—but that just means you're ahead of the curve! Keep creating amazing content and we'll be here when you're ready to analyze it.",
                "processed": 0
            }
        
        logger.info(f"✅ Raw posts fetched: {len(posts_data)} posts")
        
        # Step 6: Store raw posts without insights/comments (fire-and-forget approach)
        logger.info(f"Storing raw posts without insights/comments for user_id={user_id}")
        
        from app.instagram_toolkit.unified_media_fetch import create_unified_post_structure
        
        # Create raw post structures (without insights/comments)
        raw_posts = []
        for post in posts_data:
            unified_post = create_unified_post_structure(post)
            # Remove any existing insights/comments to ensure we start fresh
            unified_post.pop("insights", None)
            unified_post.pop("comments", None)
            raw_posts.append(unified_post)
        
        # Store raw posts directly to main table
        from app.convex_toolkit.api.insta_convex import store_unified_instagram_posts
        
        store_timer = PerformanceTimer("Raw posts storage")
        store_response = await store_unified_instagram_posts(
            user_id=user_id,
            instagram_account_id=instagram_id,
            posts=raw_posts,
            use_queue=False  # Store directly in main table, not queue
        )
        store_timer.end()
        
        if not store_response.get("success"):
            logger.error(f"Failed to store raw Instagram posts: {store_response.get('error')}")
            return {"status": "error", "error": "We're having a moment saving your Instagram posts. No worries—your content is safe! Try refreshing and let's get back to creating."}
        
        # Step 7: Use BATCH processing for post insights instead of individual tasks
        logger.info(f"Processing {len(posts_data)} posts with optimized batch processing for user_id={user_id}")
        
        # Get the list of post IDs that were just sent (robust to structure)
        successful_posts = []
        for post in raw_posts:
            post_id = post.get("postId") or post.get("id") or (post.get("data", {}).get("id") if isinstance(post.get("data"), dict) else None)
            if post_id:
                successful_posts.append(post_id)
        
        logger.info(f"✅ Raw posts stored successfully: {len(successful_posts)} posts")
        
        if successful_posts and access_token:
            try:
                # Use the same optimized batch approach as the test script
                from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
                
                # Create media types mapping for optimized batch processing
                media_types = {}
                for post in posts_data:
                    post_id = post.get('id')
                    if post_id:
                        media_types[post_id] = post.get('media_type', 'IMAGE')
                
                # Use optimized batch processing for ALL posts at once (like test script)
                logger.info(f"   🚀 Using optimized batch processing for {len(successful_posts)} posts...")
                
                # Enqueue Cloud Task for batch processing (not FastAPI background task)
                batch_task_result = enqueue_instagram_posts_batch_insights_task(
                    user_id=user_id,
                    instagram_account_id=instagram_id,
                    post_ids=successful_posts,
                    access_token=access_token,
                    media_types=media_types
                )
                
                if batch_task_result.get("success"):
                    logger.info(f"✅ Batch processing Cloud Task enqueued for {len(successful_posts)} posts: {batch_task_result.get('task_id')}")
                else:
                    logger.error(f"Failed to enqueue batch processing Cloud Task: {batch_task_result.get('error')}")
                    # Don't fail the entire request, just log the error
                
            except Exception as e:
                logger.warning(f"Error setting up batch processing for posts: {str(e)}")
                # Fallback to individual Cloud Tasks if batch setup fails
                fallback_tasks_enqueued = 0
                for post in posts_data:
                    post_id = post.get('id')
                    if post_id:
                        media_type = post.get('media_type', 'IMAGE')
                        try:
                            individual_task_result = enqueue_instagram_post_insights_task(
                                user_id=user_id,
                                instagram_account_id=instagram_id,
                                post_id=post_id,
                                access_token=access_token,
                                media_type=media_type
                            )
                            if individual_task_result.get("success"):
                                fallback_tasks_enqueued += 1
                        except Exception as individual_error:
                            logger.warning(f"Failed to enqueue individual task for post {post_id}: {str(individual_error)}")
                logger.info(f"✅ Fallback: {fallback_tasks_enqueued}/{len(posts_data)} individual post insights Cloud Tasks enqueued")
        else:
            logger.info("No posts to process or missing access token")
        
        # Step 8: Handle pagination and prefetch next 25 posts into queue
        logger.info("Handling pagination and prefetching next page into queue...")
        paging_info = media_response.get("paging", {})
        next_url = paging_info.get("next")
        has_more = bool(next_url)
        
        if next_url:
            # Fetch and store next page in queue
            logger.info(f"Prefetching next page into queue for user_id={user_id}")
            pagination_result = await fetch_and_update_pagination(
                user_id=user_id,
                instagram_account_id=instagram_id,
                access_token=access_token,
                next_url=next_url
            )
            
            if pagination_result.get("success"):
                next_page_posts = pagination_result.get("posts", [])
                if next_page_posts:
                    # Store next page posts in the queue (NOT in main table)
                    store_queue_result = await store_unified_instagram_posts(
                        user_id=user_id,
                        instagram_account_id=instagram_id,
                        posts=next_page_posts,
                        use_queue=True,  # Store in queue
                        move_to_main=False  # Don't move to main yet
                    )
                    
                    if store_queue_result.get("success"):
                        logger.info(f"✅ Prefetched {len(next_page_posts)} posts into queue for user_id={user_id}")
                        # DON'T enqueue insights tasks for these yet - they'll be handled when moved to main
                    else:
                        logger.warning(f"Failed to store next page posts in queue: {store_queue_result.get('error')}")
                
                # Update pagination state
                has_more = pagination_result.get("has_more", has_more)
                next_url = pagination_result.get("next_url", next_url)
                logger.info(f"Pagination updated: hasMore={has_more}, next_url={next_url}")
            else:
                logger.warning(f"Failed to prefetch next page: {pagination_result.get('error')}")
        else:
            # No next_url, update pagination to reflect current state
            from app.convex_toolkit.api.insta_convex import update_instagram_account_pagination
            try:
                pagination_result = await update_instagram_account_pagination(
                    user_id=user_id,
                    instagram_account_id=instagram_id,
                    next_url=None,
                    has_more_posts=False,
                    total_posts_fetched=len(posts_data)
                )
                if pagination_result.get("success"):
                    logger.info(f"Pagination info stored: hasMore=False, totalFetched={len(posts_data)}")
                else:
                    logger.warning(f"Failed to store pagination info: {pagination_result.get('error')}")
            except Exception as e:
                logger.warning(f"Failed to store pagination info: {e}")
                # Don't fail the entire operation if pagination storage fails

        # Return success response immediately (fire-and-forget)
        logger.info(f"Successfully completed Instagram profile collection for user_id={user_id}")
        return {
            "status": "success",
            "user_data": profile_data,
            "processed": len(posts_data),
            "total_fetched": len(posts_data),
            "has_more_posts": has_more,
            "next_url": next_url,
            "message": f"Successfully processed {len(posts_data)} posts. Post insights and comments will be loaded in the background."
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

        # Use the optimized batch approach to fetch post with insights and comments
        logger.info(f"Fetching Instagram post data with insights and comments for post {refresh_request.post_id}")
        
        # Import the unified fetch functions and batch processing
        from app.instagram_toolkit.unified_media_fetch import create_unified_post_structure, format_comments_data
        from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
        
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
        
        # Use optimized batch fetch for insights and comments (even for single post)
        post_id = media_data.get("id")
        if post_id:
            try:
                logger.info(f"Fetching insights and comments for post {post_id} using optimized batch processing")
                
                media_type = media_data.get("media_type", "IMAGE")
                batch_result = await fetch_posts_insights_comments_batch(
                    post_ids=[post_id],
                    access_token=access_token,
                    max_concurrent_insights=5,  # Lower concurrency for single post
                    max_concurrent_comments=5,
                    include_insights=True,
                    include_comments=True,
                    media_types={post_id: media_type}
                )
                
                # Apply batch results
                if post_id in batch_result.insights:
                    unified_post["insights"] = batch_result.insights[post_id]
                    logger.info(f"Added insights to refreshed post {post_id}")
                
                if post_id in batch_result.comments:
                    unified_post["comments"] = batch_result.comments[post_id]
                    logger.info(f"Added {len(batch_result.comments[post_id])} comments to refreshed post {post_id}")
                
                if batch_result.errors:
                    logger.warning(f"Batch processing had errors for post {post_id}: {batch_result.errors}")
                    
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
            force_refresh=request.force_refresh,
            selection_mode=request.selection_mode,
            selected_post_ids=request.selected_post_ids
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
    Fetch next page of Instagram posts for infinite scrolling.
    
    Logic:
    1. Move posts from instagramPostsQueue to instagramPosts (fast display)
    2. Enqueue insights tasks ONLY for posts that were just moved
    3. Check pagination for next_url and fetch new posts into queue (background)
    
    This prevents redundant background tasks and ensures fast UI updates.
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
        
        logger.info(f"[fetch_next_instagram_page] Starting infinite scroll for user {user_id}, account {instagram_account_id}")
        
        # Step 1: Move posts from queue to main table (PRIORITY - fast display)
        logger.info(f"[fetch_next_instagram_page] Moving posts from queue to main table for fast display...")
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
                moved_posts = move_data.get("data", {}).get("movedPosts", [])
                logger.info(f"[fetch_next_instagram_page] ✅ Moved {moved_count} posts from queue to main table")
            else:
                logger.warning(f"[fetch_next_instagram_page] Failed to move queue posts: {move_response.status_code}")
                moved_count = 0
                moved_posts = []
        
        # Step 2: Get access token for background tasks (simplified approach)
        access_token = None
        try:
            tokens_response = await get_instagram_tokens(user_id)
            if tokens_response.get("success"):
                access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
                logger.info(f"[fetch_next_instagram_page] ✅ Retrieved access token for background tasks")
            else:
                logger.warning(f"[fetch_next_instagram_page] Failed to get access token: {tokens_response.get('error')}")
        except Exception as e:
            logger.warning(f"[fetch_next_instagram_page] Exception getting access token: {str(e)}")
        
        # Step 3: Enqueue Cloud Tasks for insights ONLY for posts that were just moved (if we have access token)
        if moved_count > 0 and moved_posts and access_token:
            logger.info(f"[fetch_next_instagram_page] Enqueueing Cloud Tasks for {len(moved_posts)} moved posts")
            
            # For fetch-next-page, we can use batch processing if we have multiple posts
            if len(moved_posts) > 3:
                # Use batch processing for better performance when we have multiple posts
                logger.info(f"[fetch_next_instagram_page] Using batch processing for {len(moved_posts)} posts")
                
                # Extract post IDs and media types
                moved_post_ids = []
                moved_media_types = {}
                for moved_post in moved_posts:
                    post_id = moved_post.get("postId") or moved_post.get("id")
                    if post_id:
                        moved_post_ids.append(post_id)
                        moved_media_types[post_id] = moved_post.get("mediaType", "IMAGE")
                
                if moved_post_ids:
                    try:
                        batch_task_result = enqueue_instagram_posts_batch_insights_task(
                            user_id=user_id,
                            instagram_account_id=instagram_account_id,
                            post_ids=moved_post_ids,
                            access_token=access_token,
                            media_types=moved_media_types
                        )
                        
                        if batch_task_result.get("success"):
                            logger.info(f"[fetch_next_instagram_page] ✅ Batch Cloud Task enqueued for {len(moved_post_ids)} moved posts: {batch_task_result.get('task_id')}")
                        else:
                            logger.error(f"[fetch_next_instagram_page] Failed to enqueue batch Cloud Task: {batch_task_result.get('error')}")
                    except Exception as batch_error:
                        logger.warning(f"[fetch_next_instagram_page] Batch processing failed, falling back to individual tasks: {str(batch_error)}")
                        # Fallback to individual tasks if batch fails
                        for moved_post in moved_posts:
                            post_id = moved_post.get("postId") or moved_post.get("id")
                            media_type = moved_post.get("mediaType", "IMAGE")
                            if post_id:
                                try:
                                    individual_task_result = enqueue_instagram_post_insights_task(
                                        user_id=user_id,
                                        instagram_account_id=instagram_account_id,
                                        post_id=post_id,
                                        access_token=access_token,
                                        media_type=media_type
                                    )
                                    if individual_task_result.get("success"):
                                        logger.info(f"[fetch_next_instagram_page] Individual Cloud Task enqueued for post {post_id}")
                                except Exception as individual_error:
                                    logger.warning(f"[fetch_next_instagram_page] Failed to enqueue individual task for post {post_id}: {str(individual_error)}")
            else:
                # Use individual tasks for small numbers of posts
                logger.info(f"[fetch_next_instagram_page] Using individual Cloud Tasks for {len(moved_posts)} posts")
                tasks_enqueued = 0
                for moved_post in moved_posts:
                    post_id = moved_post.get("postId") or moved_post.get("id")
                    media_type = moved_post.get("mediaType", "IMAGE")  # Extract media type with fallback
                    if post_id:
                        try:
                            individual_task_result = enqueue_instagram_post_insights_task(
                                user_id=user_id,
                                instagram_account_id=instagram_account_id,
                                post_id=post_id,
                                access_token=access_token,
                                media_type=media_type
                            )
                            if individual_task_result.get("success"):
                                tasks_enqueued += 1
                                logger.info(f"[fetch_next_instagram_page] Cloud Task enqueued for post {post_id} with media type {media_type}")
                        except Exception as individual_error:
                            logger.warning(f"[fetch_next_instagram_page] Failed to enqueue task for post {post_id}: {str(individual_error)}")
                logger.info(f"[fetch_next_instagram_page] ✅ {tasks_enqueued}/{len(moved_posts)} individual Cloud Tasks enqueued")
        elif moved_count > 0 and not access_token:
            logger.warning(f"[fetch_next_instagram_page] No access token available, skipping insights tasks for moved posts")
        
        # Step 4: Check pagination and fetch next page into queue (background)
        logger.info(f"[fetch_next_instagram_page] Checking pagination for next page...")
        current_next_url = None
        has_more = False
        
        try:
            pagination_response = await get_instagram_account_pagination(
                user_id=user_id,
                instagram_account_id=instagram_account_id
            )
            
            if pagination_response.get("success"):
                pagination_data = pagination_response.get("data", {})
                current_next_url = pagination_data.get("nextUrl")
                has_more = bool(current_next_url)
                total_fetched = pagination_data.get("totalPostsFetched", 0)
                logger.info(f"[fetch_next_instagram_page] Current next_url: {current_next_url}, has_more: {has_more}, total_fetched: {total_fetched}")
            else:
                logger.warning(f"[fetch_next_instagram_page] Failed to get pagination info: {pagination_response.get('error')}")
        except Exception as e:
            logger.warning(f"[fetch_next_instagram_page] Exception getting pagination info: {str(e)}")
        
        # Step 5: If there's a next_url AND access token, fetch new posts into queue (synchronous)
        if current_next_url and access_token:
            logger.info(f"[fetch_next_instagram_page] ✅ Fetching next page into queue synchronously")
            # Synchronous: fetch next page and store in queue
            await fetch_and_store_next_page_in_queue(
                user_id=user_id,
                instagram_account_id=instagram_account_id,
                access_token=access_token,
                next_url=current_next_url
            )
        elif current_next_url and not access_token:
            logger.warning(f"[fetch_next_instagram_page] Next URL available but no access token, skipping fetch")
        else:
            logger.info(f"[fetch_next_instagram_page] No next_url available, no new posts to fetch")
        
        # Return with posts moved and next page fetched
        return JSONResponse(
            content={
                "success": True,
                "message": "Posts moved to main table for display and next page fetched",
                "posts_moved": moved_count,
                "has_more": has_more,
                "background_tasks_enqueued": {
                    "insights_tasks": len(moved_posts) if access_token else 0
                },
                "next_page_fetched": 1 if (current_next_url and access_token) else 0
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"[fetch_next_instagram_page] Exception occurred: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Your Instagram posts are taking a moment to load. Thanks for your patience—great content is worth waiting for!"}
        )

async def fetch_and_store_next_page_in_queue(
    user_id: str,
    instagram_account_id: str,
    access_token: str,
    next_url: str
):
    """
    Synchronous function to fetch next page and store ONLY in queue.
    NO insights tasks are enqueued here - they'll be handled when posts are moved to main.
    """
    try:
        logger.info(f"[fetch_next_page] Starting fetch_and_store_next_page_in_queue for user {user_id}")
        logger.info(f"[fetch_next_page] Next URL: {next_url}")
        
        # Import required functions (inside function to avoid circular imports)
        from app.instagram_toolkit.queue_posts_pagination import fetch_and_update_pagination
        from app.convex_toolkit.api.insta_convex import store_unified_instagram_posts
        
        # Fetch next page using existing function
        logger.info(f"[fetch_next_page] Calling fetch_and_update_pagination...")
        pagination_result = await fetch_and_update_pagination(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            access_token=access_token,
            next_url=next_url
        )
        
        if pagination_result.get("success"):
            new_posts = pagination_result.get("posts", [])
            logger.info(f"[fetch_next_page] ✅ Fetched {len(new_posts)} new posts")
            
            if new_posts:
                # Store posts ONLY in queue - NO insights tasks yet
                logger.info(f"[fetch_next_page] Storing {len(new_posts)} posts in queue...")
                store_result = await store_unified_instagram_posts(
                    user_id=user_id,
                    instagram_account_id=instagram_account_id,
                    posts=new_posts,
                    use_queue=True,
                    move_to_main=False  # Keep in queue only
                )
                
                if store_result.get("success"):
                    logger.info(f"[fetch_next_page] ✅ Stored {len(new_posts)} posts in queue (NO insights tasks enqueued)")
                else:   
                    logger.error(f"[fetch_next_page] Failed to store posts in queue: {store_result.get('error')}")
            else:
                logger.info(f"[fetch_next_page] No new posts to store")
        else:
            logger.warning(f"[fetch_next_page] Failed to fetch new posts: {pagination_result.get('error')}")
            
    except Exception as e:
        logger.exception(f"[fetch_next_page] Error in fetch_and_store_next_page_in_queue: {str(e)}")

@background_router.post("/instagram/patch-profile-insights")
async def patch_profile_insights_task(payload: PatchProfileInsightsPayload):
    """
    Background task to fetch profile insights and patch only present fields to instagramAccounts.
    """
    try:
        insights_data = await fetch_profile_insights(payload.access_token)
        # Build patch object with only present fields
        possible_fields = [
            "insights",
            "age_breakdown",
            "city_breakdown",
            "contact_button_type_breakdown",
            "country_breakdown",
            "follow_type_breakdown",
            "gender_breakdown",
            "media_product_type_breakdown",
            "pagination",
            "diffs"
        ]
        patch = {field: insights_data[field] for field in possible_fields if field in insights_data and insights_data[field] is not None}
        if patch:
            patch_result = await patch_instagram_account_fields(
                user_id=payload.user_id,
                instagram_account_id=payload.instagram_account_id,
                update_fields=patch
            )
            logger.info(f"Patched instagramAccounts for user {payload.user_id} with fields: {list(patch.keys())}")
            return {"status": "success", "patched_fields": list(patch.keys())}
        else:
            logger.info(f"No new fields to patch for user {payload.user_id}")
            return {"status": "noop", "message": "No fields to patch"}
    except Exception as e:
        logger.error(f"Error in patch_profile_insights_task: {str(e)}")
        return {"status": "error", "error": str(e)}

@background_router.post("/instagram/patch-post-insights")
async def patch_post_insights_task(payload: PatchPostInsightsPayload):
    """
    Background task to fetch post insights and comments and patch only present fields to instagramPosts.
    Uses optimized batch processing for better performance.
    """
    try:
        from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
        
        # Create media_types mapping like the test script does
        media_types = None
        if payload.media_type:
            media_types = {payload.post_id: payload.media_type}
            logger.info(f"Using media type {payload.media_type} for post {payload.post_id}")
        else:
            logger.info(f"No media type provided for post {payload.post_id}, using default metrics")
        
        # Use optimized batch processing (even for single post for consistency)
        batch_result = await fetch_posts_insights_comments_batch(
            post_ids=[payload.post_id],
            access_token=payload.access_token,
            max_concurrent_insights=3,  # Lower concurrency for background tasks
            max_concurrent_comments=3,
            include_insights=True,
            include_comments=True,
            media_types=media_types  # Use proper media types mapping
        )
        
        # Build patch object with only present fields
        patch_fields = {}
        
        # Add insights if available (already in transformed format)
        if payload.post_id in batch_result.insights:
            patch_fields["insights"] = batch_result.insights[payload.post_id]
        
        # Add comments if available (already formatted with timestamps by batch processing)
        if payload.post_id in batch_result.comments:
            patch_fields["comments"] = batch_result.comments[payload.post_id]
        
        if patch_fields:
            patch_result = await patch_instagram_post_fields(
                user_id=payload.user_id,
                instagram_account_id=payload.instagram_account_id,
                post_id=payload.post_id,
                update_fields=patch_fields
            )
            logger.info(f"Patched instagramPosts for user {payload.user_id}, post {payload.post_id} with fields: {list(patch_fields.keys())}")
            return {"status": "success", "patched_fields": list(patch_fields.keys())}
        else:
            logger.info(f"No new fields to patch for user {payload.user_id}, post {payload.post_id}")
            
            # Log any errors from batch processing
            if batch_result.errors:
                logger.warning(f"Batch processing errors for post {payload.post_id}: {batch_result.errors}")
                
        return {"status": "noop", "message": "No fields to patch"}
    except Exception as e:
        logger.error(f"Error in patch_post_insights_task: {str(e)}")
        return {"status": "error", "error": str(e)}

@background_router.post("/instagram/patch-post-insights-queue")
async def patch_post_insights_queue_task(payload: PatchPostInsightsQueuePayload):
    """
    Background task to fetch post insights and comments and patch only present fields.
    Tries queue table first, then main table if post has moved (handles race condition).
    Uses optimized batch processing for better performance.
    """
    try:
        from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
        
        # Create media_types mapping like the test script does
        media_types = None
        if payload.media_type:
            media_types = {payload.post_id: payload.media_type}
            logger.info(f"Using media type {payload.media_type} for post {payload.post_id}")
        else:
            logger.info(f"No media type provided for post {payload.post_id}, using default metrics")
        
        # Use optimized batch processing (even for single post for consistency)
        batch_result = await fetch_posts_insights_comments_batch(
            post_ids=[payload.post_id],
            access_token=payload.access_token,
            max_concurrent_insights=3,  # Lower concurrency for background tasks
            max_concurrent_comments=3,
            include_insights=True,
            include_comments=True,
            media_types=media_types  # Use proper media types mapping
        )
        
        # Build patch object with only present fields
        patch_fields = {}
        
        # Add insights if available (already in transformed format)
        if payload.post_id in batch_result.insights:
            patch_fields["insights"] = batch_result.insights[payload.post_id]
        
        # Add comments if available (already formatted with timestamps by batch processing)
        if payload.post_id in batch_result.comments:
            patch_fields["comments"] = batch_result.comments[payload.post_id]
        
        if patch_fields:
            # Try queue table first
            from app.convex_toolkit.api.insta_convex import patch_instagram_queue_post_fields, patch_instagram_post_fields
            
            queue_result = await patch_instagram_queue_post_fields(
                user_id=payload.user_id,
                instagram_account_id=payload.instagram_account_id,
                post_id=payload.post_id,
                update_fields=patch_fields
            )
            
            if queue_result.get("success"):
                logger.info(f"Patched instagramPostsQueue for user {payload.user_id}, post {payload.post_id} with fields: {list(patch_fields.keys())}")
                return {"status": "success", "patched_fields": list(patch_fields.keys()), "table": "queue"}
            else:
                # Post not in queue, try main table (race condition - post moved)
                logger.info(f"Post {payload.post_id} not found in queue, trying main table...")
                main_result = await patch_instagram_post_fields(
                    user_id=payload.user_id,
                    instagram_account_id=payload.instagram_account_id,
                    post_id=payload.post_id,
                    update_fields=patch_fields
                )
                
                if main_result.get("success"):
                    logger.info(f"Patched instagramPosts (main) for user {payload.user_id}, post {payload.post_id} with fields: {list(patch_fields.keys())}")
                    return {"status": "success", "patched_fields": list(patch_fields.keys()), "table": "main"}
                else:
                    logger.error(f"Failed to patch post {payload.post_id} in both queue and main tables")
                    return {"status": "error", "error": "Post not found in queue or main table"}
        else:
            logger.info(f"No new fields to patch for user {payload.user_id}, post {payload.post_id}")
            
            # Log any errors from batch processing
            if batch_result.errors:
                logger.warning(f"Batch processing errors for post {payload.post_id}: {batch_result.errors}")
                
            return {"status": "noop", "message": "No fields to patch"}
    except Exception as e:
        logger.error(f"Error in patch_post_insights_queue_task: {str(e)}")
        return {"status": "error", "error": str(e)}

@background_router.post("/instagram/patch-posts-batch-insights")
async def patch_posts_batch_insights_task(payload: PatchPostsBatchInsightsPayload):
    """
    Background task to fetch post insights and comments for multiple posts using optimized batch processing.
    This replicates the efficient approach from the test script for better performance.
    """
    try:
        logger.info(f"[batch_background] Starting batch processing for {len(payload.post_ids)} posts")
        
        from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
        from app.convex_toolkit.api.insta_convex import patch_instagram_post_fields
        
        # Use optimized batch processing for ALL posts at once (like test script)
        batch_result = await fetch_posts_insights_comments_batch(
            post_ids=payload.post_ids,
            access_token=payload.access_token,
            max_concurrent_insights=15,  # Higher concurrency for batch processing
            max_concurrent_comments=12,
            include_insights=True,
            include_comments=True,
            media_types=payload.media_types  # Use proper media types mapping
        )
        
        # Log batch processing results (like test script)
        timing = batch_result.timing
        logger.info(f"[batch_background] ✅ Batch processing completed in {timing.get('total_time', 0):.2f}s")
        logger.info(f"[batch_background] 📊 Performance: {timing.get('avg_time_per_post', 0):.2f}s per post")
        logger.info(f"[batch_background] 📡 API calls made: {timing.get('api_calls_made', 0)}")
        logger.info(f"[batch_background] 📈 Results: {len(batch_result.insights)} insights, {len(batch_result.comments)} comments")
        
        if batch_result.errors:
            logger.warning(f"[batch_background] ⚠️ Batch processing errors: {len(batch_result.errors)}")
        
        # Apply batch results to posts (like test script)
        patched_count = 0
        for post_id in payload.post_ids:
            try:
                # Build patch object from batch results
                patch_fields = {}
                
                # Add insights if available from batch results (already transformed)
                if post_id in batch_result.insights:
                    patch_fields["insights"] = batch_result.insights[post_id]
                
                # Add comments if available from batch results (already in correct format)
                if post_id in batch_result.comments:
                    patch_fields["comments"] = batch_result.comments[post_id]
                
                if patch_fields:
                    # Patch main table (like background endpoint)
                    patch_result = await patch_instagram_post_fields(
                        user_id=payload.user_id,
                        instagram_account_id=payload.instagram_account_id,
                        post_id=post_id,
                        update_fields=patch_fields
                    )
                    
                    if patch_result.get("success"):
                        patched_count += 1
                        logger.info(f"[batch_background] ✅ Post {post_id} patched successfully")
                    else:
                        logger.error(f"[batch_background] ❌ Failed to patch post {post_id}: {patch_result.get('error')}")
                else:
                    logger.info(f"[batch_background] ✅ Post {post_id} processed (no fields to patch)")
                        
            except Exception as e:
                logger.error(f"[batch_background] ❌ Error processing post {post_id}: {str(e)}")
        
        logger.info(f"[batch_background] 🎉 Batch processing completed: {patched_count}/{len(payload.post_ids)} posts patched successfully")
        
        return {
            "status": "success",
            "posts_processed": len(payload.post_ids),
            "posts_patched": patched_count,
            "total_time": timing.get('total_time', 0),
            "api_calls_made": timing.get('api_calls_made', 0)
        }
                
    except Exception as e:
        logger.exception(f"[batch_background] Error in batch processing: {str(e)}")
        return {"status": "error", "error": str(e)}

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

@router.post("/refresh-posts-new")
async def refresh_instagram_posts_new(payload: Dict[str, Any] = Body(...)):
    """
    Refresh Instagram posts using the new optimized logic.
    
    This endpoint:
    1. Gets Instagram account data and access token using existing functions
    2. Fetches existing post IDs using existing functions  
    3. Calls the refresh_posts_new function to handle the refresh logic
    
    Args:
        payload: Contains user_id and instagram_account_id
        
    Returns:
        Success response with new posts data
    """
    from app.instagram_toolkit.refresh_posts_new import refresh_posts_new
    from app.convex_toolkit.api.insta_convex import get_instagram_account, get_existing_post_ids
    
    try:
        # Extract required fields from payload
        user_id = payload.get("user_id")
        instagram_account_id = payload.get("instagram_account_id")
        
        if not user_id or not instagram_account_id:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Missing required fields: user_id, instagram_account_id"
                }
            )
        
        # Step 1: Get Instagram account data and access token using existing function
        logger.info(f"Getting Instagram account data for user {user_id}")
        account_response = await get_instagram_account(user_id)
        
        if not account_response.get("success"):
            logger.error(f"Failed to get Instagram account: {account_response.get('error')}")
            return JSONResponse(
                status_code=404,
                content={
                    "success": False,
                    "error": "Instagram account not found. Please reconnect your Instagram account."
                }
            )
        
        account_data = account_response.get("data", {}).get("account", {})
        access_token = account_data.get("token", {}).get("accessToken")
        account_instagram_id = account_data.get("instagramAccountId")
        
        if not access_token:
            logger.error(f"No access token found for user {user_id}")
            return JSONResponse(
                status_code=401,
                content={
                    "success": False,
                    "error": "Instagram access token not found. Please reconnect your Instagram account."
                }
            )
        
        # Verify account ID matches
        if account_instagram_id != instagram_account_id:
            logger.error(f"Account ID mismatch: expected {instagram_account_id}, got {account_instagram_id}")
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Instagram account ID mismatch"
                }
            )
        
        # Step 2: Get existing post IDs using existing function
        logger.info(f"Getting existing post IDs for user {user_id}, account {instagram_account_id}")
        existing_posts_response = await get_existing_post_ids(user_id, instagram_account_id)
        
        if not existing_posts_response.get("success"):
            logger.warning(f"Failed to get existing post IDs: {existing_posts_response.get('error')}")
            existing_post_ids = []  # Continue with empty list if this fails
        else:
            existing_post_ids = existing_posts_response.get("data", [])
        
        logger.info(f"Found {len(existing_post_ids)} existing posts")
        
        # Step 3: Call the refresh_posts_new function with all required data
        logger.info(f"Starting refresh process for user {user_id}")
        result = await refresh_posts_new(
            user_id=user_id,
            access_token=access_token,
            instagram_account_id=instagram_account_id,
            existing_post_ids=existing_post_ids,
            limit=25
        )
        
        if result.get("success"):
            logger.info(f"Refresh completed successfully: {result.get('new_posts', 0)} new posts")
            return JSONResponse(
                status_code=200,
                content=result
            )
        else:
            logger.error(f"Refresh failed: {result.get('error')}")
            return JSONResponse(
                status_code=500,
                content=result
            )
    
    except Exception as e:
        logger.error(f"Error in refresh_instagram_posts_new: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": "Internal server error. Please try again later."
            }
        )

