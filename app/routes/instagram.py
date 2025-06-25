from fastapi import APIRouter, Request, HTTPException, status, Body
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
    store_instagram_tracker_analysis,
    store_instagram_post_analysis
)
import logging
import asyncio
import json
from fastapi.responses import JSONResponse
from app.agents.instagram.batch_analysis import analyze_post_batch
from app.agents.instagram.runner import analyze_post, user_analytics
from app.utility.json_to_markdown import clean_instagram_post_insights, clean_instagram_activity_insights
from app.utility.instagram_auth import create_instagram_auth_url
from app.instagram_toolkit.unified_fetch import unified_instagram_fetch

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

        # Extract token info from payload
        access_token = token_data.get("access_token")
        instagram_id = str(token_data.get("instagram_id"))  # Convert to string
        token_result = token_data.get("token_result", {})

        if not access_token or not instagram_id:
            return {"status": "error", "error": "Missing required token data in payload"}

        # Fetch Instagram profile data (user info and media)
        logger.info(f"Fetching Instagram profile data for user_id={user_id}")
        profile_data = await fetch_user_data(access_token)

        # Fetch profile insights to include with profile data
        logger.info(f"Fetching profile insights for user_id={user_id}")
        profile_insights = await fetch_profile_insights(access_token)
        if "error" in profile_insights:
            logger.warning(f"Could not fetch profile insights: {profile_insights.get('error')}")
            profile_insights = None

        # Prepare token data for consolidated storage
        expires_in = token_result.get("expires_in")
        expires_at = None
        if expires_in:
            import time
            expires_at = int(time.time()) + int(expires_in)

        scope = token_result.get("scope", "").split(" ") if isinstance(token_result.get("scope"), str) else []
        
        # Ensure scope is always a string for Convex validator
        scope_string = " ".join(scope) if isinstance(scope, list) else str(scope)
        
        token_data = {
            "accessToken": access_token,
            "expiryDate": expires_at or 0,
            "scope": scope_string,
            "lastRefreshed": int(time.time() * 1000)
        }

        # Store profile data, token, and insights in one consolidated call
        store_result = await store_instagram_profile_data(
            user_id=user_id,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=profile_data.get("username"),
            token_data=token_data,
            profile_insights=profile_insights
        )
        if not store_result.get('success'):
            logger.error(f"Failed to store Instagram profile: {store_result.get('error', {}).get('message')}")
            return {"status": "error", "error": f"Failed to store profile: {store_result.get('error', {}).get('message')}"}
        logger.info(f"Successfully stored Instagram profile, token, and insights for user_id={user_id}")

        # Use the new unified approach instead of manual processing
        logger.info(f"Starting unified Instagram fetch for user_id={user_id}")
        unified_result = await unified_instagram_fetch(
            user_id=user_id,
            access_token=access_token,
            instagram_account_id=instagram_id,
            username=profile_data.get("username"),
            limit=None  # Fetch all posts
        )
        
        if not unified_result.get('success'):
            logger.error(f"Failed to fetch unified Instagram data: {unified_result.get('error')}")
            return {"status": "error", "error": f"Failed to fetch unified data: {unified_result.get('error')}"}
        
        logger.info(f"Successfully completed unified Instagram fetch for user_id={user_id}")
        logger.info(f"Posts processed: {unified_result.get('processed', 0)}")
        logger.info(f"Total fetched: {unified_result.get('total_fetched', 0)}")
        logger.info(f"Errors: {unified_result.get('errors', 0)}")

        # Return success response
        logger.info(f"Successfully completed Instagram profile collection for user_id={user_id}")
        return {
            "status": "success",
            "user_data": profile_data,
            "unified_result": unified_result,
            "message": f"Successfully processed {unified_result.get('processed', 0)} posts"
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
            return JSONResponse(status_code=401, content={"status": "error", "error": "Authentication required"})
        
        logger.info(f"Refreshing Instagram post {refresh_request.post_id} for user {user_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {user_id}: {tokens_response.get('error')}")
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Failed to get Instagram access token"}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {user_id}")
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "No Instagram access token found"}
            )

        # Get Instagram account data to extract the account ID
        account_response = await get_instagram_account(user_id)
        logger.info(f"DEBUG: Full account response for user {user_id}: {account_response}")
        
        if not account_response.get("success"):
            logger.error(f"Failed to get Instagram account for user {user_id}: {account_response.get('error')}")
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "Failed to get Instagram account data"}
            )

        instagram_account_id = account_response.get("data", {}).get("account", {}).get("instagramAccountId")
        logger.info(f"DEBUG: Extracted Instagram account ID for user {user_id}: {instagram_account_id}")
        
        if not instagram_account_id:
            logger.error(f"No Instagram account ID found for user {user_id}")
            return JSONResponse(
                status_code=400,
                content={"status": "error", "error": "No Instagram account ID found"}
            )

        # Use the unified approach to fetch post with insights and comments
        logger.info(f"Fetching Instagram post data with insights and comments for post {refresh_request.post_id}")
        
        # Import the unified fetch functions
        from app.instagram_toolkit.unified_fetch import create_unified_post_structure, format_insights_data, format_comments_data
        from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
        from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
        
        # Fetch basic media data
        media_data = await fetch_media_by_id(refresh_request.post_id, access_token)
        
        if "error" in media_data:
            logger.error(f"Error fetching Instagram post {refresh_request.post_id}: {media_data['error']}")
            return JSONResponse(
                status_code=500,
                content={"status": "error", "error": f"Failed to fetch post data: {media_data['error']}"}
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
                content={"status": "error", "error": f"Failed to store post: {store_result.get('error', {}).get('message')}"}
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
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})

@router.post("/refresh-posts-and-analysis")
async def refresh_instagram_posts_and_analysis(payload: TaskPayload):
    """
    Refresh Instagram posts data and generate fresh tracker analysis.
    
    This endpoint:
    1. Fetches all posts from Instagram API using fetch_media_data
    2. Stores posts in Convex database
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
            content={"status": "error", "error": "Instagram account ID is required"}
        )

    try:
        logger.info(f"Starting Instagram posts refresh and analysis for user {user_id}, account {instagram_id}")
        
        # Get Instagram tokens
        tokens_response = await get_instagram_tokens(user_id)
        if not tokens_response.get("success"):
            logger.error(f"Failed to get Instagram tokens for user {user_id}: {tokens_response.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "Failed to get Instagram tokens"}
            )
        
        access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
        if not access_token:
            logger.error(f"No access token found for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"status": "error", "error": "No Instagram access token found"}
            )

        # Step 1: Fetch fresh media data from Instagram API
        logger.info(f"Fetching fresh Instagram media data for user {user_id}")
        media_data = await fetch_media_data(access_token)
        
        if 'error' in media_data:
            logger.error(f"Error fetching Instagram media: {media_data['error']}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": f"Failed to fetch Instagram media: {media_data['error']}"}
            )
        
        posts = media_data.get("data", [])
        logger.info(f"Fetched {len(posts)} posts from Instagram API for user {user_id}")
        
        if not posts:
            logger.warning(f"No Instagram posts found for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"status": "error", "error": "No Instagram posts found"}
            )

        # Step 2: Use unified fetch to get posts with insights and comments
        logger.info(f"Processing {len(posts)} posts with unified fetch for user {user_id}")
        
        # Import the unified fetch function
        from app.instagram_toolkit.unified_fetch import unified_instagram_fetch
        
        # Use the unified fetch function which handles insights and comments
        unified_result = await unified_instagram_fetch(
            user_id=user_id,
            access_token=access_token,
            instagram_account_id=instagram_id,
            limit=len(posts)  # Process all posts
        )
        
        if not unified_result.get('success'):
            logger.error(f"Failed to fetch unified Instagram data: {unified_result.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": f"Failed to fetch unified data: {unified_result.get('error')}"}
            )
        
        processed_count = unified_result.get('processed', 0)
        logger.info(f"Successfully processed {processed_count} posts with unified fetch for user {user_id}")

        # Step 3: Process posts data into activity data for analysis
        logger.info(f"Processing {len(posts)} posts into activity data for user {user_id}")
        
        from datetime import datetime, timezone, timedelta
        
        # Helper function to fix timezone format
        def fix_timezone_format(date_str: str) -> str:
            """Fix timezone format for datetime parsing."""
            if date_str.endswith('Z'):
                return date_str.replace('Z', '+00:00')
            # Handle Instagram's +0000 format and convert to +00:00
            if date_str.endswith('+0000'):
                return date_str.replace('+0000', '+00:00')
            if date_str.endswith('-0000'):
                return date_str.replace('-0000', '+00:00')
            return date_str
        
        # Helper function to format time ago
        def format_time_ago(td: timedelta) -> str:
            """Format timedelta to human readable string."""
            days = td.days
            if days == 0:
                hours = td.seconds // 3600
                if hours == 0:
                    minutes = td.seconds // 60
                    return f"{minutes} minutes ago" if minutes > 1 else "1 minute ago"
                return f"{hours} hours ago" if hours > 1 else "1 hour ago"
            elif days == 1:
                return "1 day ago"
            elif days < 7:
                return f"{days} days ago"
            elif days < 30:
                weeks = days // 7
                return f"{weeks} weeks ago" if weeks > 1 else "1 week ago"
            elif days < 365:
                months = days // 30
                return f"{months} months ago" if months > 1 else "1 month ago"
            else:
                years = days // 365
                return f"{years} years ago" if years > 1 else "1 year ago"
        
        # Get current date and 7 days ago
        current_date = datetime.now(timezone.utc)
        seven_days_ago = current_date - timedelta(days=7)
        
        # Track posts within last 7 days
        recent_posts = []
        
        # Initialize activity data structure
        activity_data = {
            "last_post": {
                "date": None,
                "type": None,
                "time_ago": None
            },
            "posting_frequency": {
                "has_recent_posts": False,
                "average_days_between_posts": None,
                "total_posts_last_7_days": "0"
            },
            "media_distribution": {
                "regular_post": "0%",
                "carousel": "0%",
                "reel": "0%",
                "story": "0%"
            }
        }
        
        # Track post type counts
        post_type_counts = {
            "regular_post": 0,
            "carousel": 0,
            "reel": 0,
            "story": 0
        }
        
        for media in posts:
            # Fix timezone format using our helper function
            timestamp_str = fix_timezone_format(media['timestamp'])
            timestamp = datetime.fromisoformat(timestamp_str)
            
            # Ensure timestamp is timezone-aware
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            
            # Track last post dates by type and count posts
            media_type = media['media_type']
            
            # Count all posts regardless of date
            if media_type == 'IMAGE':
                post_type_counts['regular_post'] += 1
                if not activity_data['last_post']['date'] or timestamp > datetime.fromisoformat(fix_timezone_format(activity_data['last_post']['date'])):
                    activity_data['last_post'].update({
                        "date": timestamp.isoformat(),
                        "type": "regular_post",
                        "time_ago": format_time_ago(current_date - timestamp)
                    })
            elif media_type == 'CAROUSEL_ALBUM':
                post_type_counts['carousel'] += 1
                if not activity_data['last_post']['date'] or timestamp > datetime.fromisoformat(fix_timezone_format(activity_data['last_post']['date'])):
                    activity_data['last_post'].update({
                        "date": timestamp.isoformat(),
                        "type": "carousel",
                        "time_ago": format_time_ago(current_date - timestamp)
                    })
            elif media_type == 'VIDEO':
                post_type_counts['reel'] += 1
                if not activity_data['last_post']['date'] or timestamp > datetime.fromisoformat(fix_timezone_format(activity_data['last_post']['date'])):
                    activity_data['last_post'].update({
                        "date": timestamp.isoformat(),
                        "type": "reel",
                        "time_ago": format_time_ago(current_date - timestamp)
                    })
            
            # Check if post is within last 7 days
            if timestamp >= seven_days_ago:
                recent_posts.append(media)
                activity_data['posting_frequency']['total_posts_last_7_days'] = str(len(recent_posts))
        
        # Calculate average days between posts
        if len(posts) > 1:
            timestamps = [datetime.fromisoformat(fix_timezone_format(m['timestamp'])) for m in posts]
            timestamps.sort()
            total_days = (timestamps[-1] - timestamps[0]).days
            if total_days > 0:
                activity_data['posting_frequency']['average_days_between_posts'] = str(round(total_days / (len(timestamps) - 1), 1))
        
        activity_data['posting_frequency']['has_recent_posts'] = len(recent_posts) > 0
        
        # Calculate media distribution percentages
        total_posts = sum(post_type_counts.values())
        
        if total_posts > 0:
            activity_data['media_distribution'] = {
                k: f"{(v/total_posts)*100:.0f}%" 
                for k, v in post_type_counts.items()
            }
        
        logger.info(f"Processed activity data for user {user_id}: {len(posts)} posts, {len(recent_posts)} recent posts")

        # Step 4: Run instagram_activity agent to generate tracker analysis
        logger.info(f"Running Instagram activity analysis for user {user_id}")
        
        # Import the instagram_activity agent
        from app.agents.instagram.instagram_activity import analyze_instagram_activity
        
        # Run the activity analysis with processed data
        analysis_result = await analyze_instagram_activity(activity_data)
        
        if not analysis_result:
            logger.error(f"Instagram activity analysis failed for user {user_id}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Failed to generate activity analysis"}
            )
        
        logger.info(f"Successfully generated activity analysis for user {user_id}")

        # Step 5: Store tracker analysis in Convex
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
            "posts_refreshed": processed_count,
            "message": f"Successfully refreshed {processed_count} posts with insights and comments, and generated fresh analysis"
        }

    except Exception as e:
        logger.exception(f"Error during Instagram posts refresh and analysis: {str(e)}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": str(e)}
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
                detail=analysis['error']
            )
        
        # Extract and convert the MediaDataAnalysis model to dictionary
        analysis_model = analysis.get('analysis')
        if hasattr(analysis_model, 'model_dump'):
            # Convert Pydantic model to dictionary
            analysis_data = analysis_model.model_dump()
        elif hasattr(analysis_model, 'dict'):
            # Fallback for older Pydantic versions
            analysis_data = analysis_model.dict()
        else:
            # If it's already a dict or other type
            analysis_data = analysis_model if isinstance(analysis_model, dict) else {}
        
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
            detail=f"Internal server error: {str(e)}"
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
                detail=analysis['error']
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
            detail=f"Internal server error: {str(e)}"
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
                detail="user_id is required for insights generation"
            )
        
        if not request.instagram_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="instagram_account_id is required for insights generation. Please connect your Instagram account first."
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
            detail=f"Internal server error: {str(e)}"
        )