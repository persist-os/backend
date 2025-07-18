import os
import time
from typing import Dict, Any, List, Optional
import logging
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api
import httpx

logger = logging.getLogger(__name__)

async def store_unified_instagram_posts(
    user_id: str,
    instagram_account_id: str,
    posts: List[Dict[str, Any]],
    use_queue: bool = False,
    move_to_main: bool = True
) -> Dict[str, Any]:
    """
    Store unified Instagram posts with embedded insights and comments in one call.
    This is the new primary function for storing Instagram data.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        posts: List of unified post dictionaries with insights and comments
        use_queue: If True, uses the queue system (for initial fetches). If False, stores directly to main table.
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    if not posts or not isinstance(posts, list):
        return {"success": False, "error": {"message": "No posts provided or invalid format", "user_id": user_id}}

    try:
        response = await call_convex_api(
            "api/instagram/unified_posts",
            method="POST",
            args={
                "userId": user_id,
                "instagramAccountId": instagram_account_id,
                "posts": posts,
                "useQueue": use_queue,
                "moveToMain": move_to_main
            }
        )
        
        if response.get("success"):
            return {"success": True, "data": response.get("data", {})}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error storing unified Instagram posts for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def delete_instagram_data(user_id: str) -> Dict[str, Any]:
    """
    Delete all Instagram data for a user.
    
    Args:
        user_id: Convex user ID
        
    Returns:
        Response indicating success or failure
    """
    if not CONVEX_HTTP_URL:
        return {"error": {"message": "CONVEX_HTTP_URL environment variable not set"}}
    
    try:
        response = await call_convex_api(f"instagram/{user_id}/delete", method="POST", args={})
        if response.get("success"):
            return response.get("data", {})
        logger.error("Error from Convex: %s", response.get("message"))
        return {"error": {"message": response.get("message"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error deleting Instagram data for user {user_id}: {str(e)}")
        return {"error": {"message": str(e), "user_id": user_id}}

async def save_instagram_token(
    user_id: str,
    instagram_id: str,
    username: str,
    access_token: str,
    refresh_token: str,
) -> Dict[str, Any]:
    """
    Save Instagram token to Convex.
    
    Args:
        user_id: Convex user ID
        instagram_id: Instagram account ID
        username: Instagram username
        access_token: Instagram access token
        refresh_token: Instagram refresh token
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "instagramAccountId": instagram_id,
        "username": username,
        "accessToken": access_token,
        "refreshToken": refresh_token,
    }

    try:
        # Call the Convex API using the generic function
        response = await call_convex_api("api/saveInstagramToken", method="POST", args=args)

        # Return the response
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def get_instagram_tokens(user_id: str) -> Dict[str, Any]:
    """
    Get Instagram tokens for a user.
    
    Args:
        user_id: Convex user ID
        
    Returns:
        Response containing the Instagram tokens if successful
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/tokens", method="GET", args={})
        if response.get("success"):
            tokens = response.get("data", {}).get("tokens", {})
            if not tokens:
                logger.warning("No Instagram tokens found for user %s", user_id)
                return {"success": False, "error": {"message": "No Instagram tokens found", "user_id": user_id}}
            return {"success": True, "data": {"tokens": tokens}}
        logger.error("Error from Convex: %s", response.get("message"))
        return {"success": False, "error": {"message": response.get("message"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram tokens for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_instagram_account(user_id: str) -> Dict[str, Any]:
    """
    Get Instagram account data for a user.
    
    Args:
        user_id: Convex user ID
        
    Returns:
        Response containing the Instagram account data if successful
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        # Call the Convex query to get Instagram account
        response = await call_convex_api(f"api/users/{user_id}/instagram/account", method="GET", args={})
        logger.info(f"[insta_convex.py] Convex response received for user {user_id}")
        
        if response.get("success"):
            # The response is wrapped by format_api_response: { "success": true, "data": { "success": true, "account": {...} } }
            convex_data = response.get("data", {})
            logger.info(f"[insta_convex.py] Actual Convex data for user {user_id}")
            
            if convex_data.get("success"):
                account = convex_data.get("account", {})
                logger.info(f"[insta_convex.py] Extracted account data for user {user_id}: {account}")
                
                if not account or account is None:
                    logger.warning("No Instagram account found for user %s", user_id)
                    return {"success": False, "error": {"message": "No Instagram account found", "user_id": user_id}}
                return {"success": True, "data": {"account": account}}
            else:
                error_msg = convex_data.get("error", "Unknown error from Convex")
                logger.error("Error from Convex: %s", error_msg)
                return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
        else:
            error_msg = response.get("message", "Unknown error from API call")
            logger.error("Error from API call: %s", error_msg)
            return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram account for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def update_instagram_token(
    user_id: str,
    instagram_account_id: str,
    access_token: str,
    expires_at: int,
    scope: List[str],
) -> Dict[str, Any]:
    """
    Update Instagram token for a user (now stored in instagramAccounts).
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        access_token: New Instagram access token
        expires_at: Token expiration timestamp
        scope: List of permission scopes
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    args = {
        "userId": user_id,
        "instagramAccountId": instagram_account_id,
        "accessToken": access_token,
        "expiresAt": expires_at,
        "scope": scope,
    }

    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/token", method="POST", args=args)
        if response.get("success"):
            return response.get("data", {})
        logger.error("Error from Convex: %s", response.get("message"))
        return {"error": {"message": response.get("message"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error updating Instagram token for user {user_id}: {str(e)}")
        return {"error": {"message": str(e), "user_id": user_id}}
    
async def store_instagram_profile_data(
    user_id: str,
    instagram_id: str,
    profile_data: dict,
    username: Optional[str] = None,
    token_data: Optional[dict] = None,
    age_breakdown: Optional[list] = None,
    city_breakdown: Optional[list] = None,
    contact_button_type_breakdown: Optional[list] = None,
    country_breakdown: Optional[list] = None,
    follow_type_breakdown: Optional[list] = None,
    gender_breakdown: Optional[list] = None,
    media_product_type_breakdown: Optional[list] = None,
    insights: Optional[dict] = None,
    pagination: Optional[dict] = None,
    diffs: Optional[list] = None,
    created_at: Optional[int] = None,
    updated_at: Optional[int] = None,
) -> dict:
    """
    Store Instagram profile data in Convex database (updated for new schema).

    Args:
        user_id: Convex user ID
        instagram_id: Instagram account ID
        profile_data: Instagram profile data as returned by fetch_user_data
        username: Instagram username (optional, but recommended)
        token_data: Token information dict with accessToken, expiryDate, scope, lastRefreshed
        age_breakdown: Age breakdown data
        city_breakdown: City breakdown data
        contact_button_type_breakdown: Contact button type breakdown data
        country_breakdown: Country breakdown data
        follow_type_breakdown: Follow type breakdown data
        gender_breakdown: Gender breakdown data
        media_product_type_breakdown: Media product type breakdown data
        insights: General insights data
        pagination: Pagination information
        diffs: Change tracking data
        created_at: Timestamp when profile was created (ms since epoch)
        updated_at: Timestamp when profile was updated (ms since epoch)
    Returns:
        Response from Convex with structure: { success: true, status: "created/updated", instagramAccountId: "..." }
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    # Validate required fields
    if not profile_data or not isinstance(profile_data, dict):
        return {"success": False, "error": {"message": "Invalid profile data format"}}
    
    if not profile_data.get("id"):
        return {"success": False, "error": {"message": "profileData.id is required"}}
    
    if not instagram_id:
        return {"success": False, "error": {"message": "instagramAccountId is required"}}
    
    username = username or profile_data.get("username")
    if not username:
        return {"success": False, "error": {"message": "username is required"}}

    # Convert instagram_id to string if it's a number
    instagram_id = str(instagram_id)

    # Prepare the arguments for the new schema
    args = {
        "userId": user_id,
        "instagramAccountId": instagram_id,
        "username": username,
        "profileData": profile_data,
        "createdAt": created_at or int(time.time() * 1000),
        "updatedAt": updated_at or int(time.time() * 1000),
    }
    
    # Add optional fields if provided
    if token_data:
        args["token"] = token_data
    if age_breakdown:
        args["age_breakdown"] = age_breakdown
    if city_breakdown:
        args["city_breakdown"] = city_breakdown
    if contact_button_type_breakdown:
        args["contact_button_type_breakdown"] = contact_button_type_breakdown
    if country_breakdown:
        args["country_breakdown"] = country_breakdown
    if follow_type_breakdown:
        args["follow_type_breakdown"] = follow_type_breakdown
    if gender_breakdown:
        args["gender_breakdown"] = gender_breakdown
    if media_product_type_breakdown:
        args["media_product_type_breakdown"] = media_product_type_breakdown
    if insights:
        args["insights"] = insights
    if pagination:
        args["pagination"] = pagination
    if diffs:
        args["diffs"] = diffs
    
    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/profile", method="POST", args=args)
        if response.get("success"):
            # Return the response with the correct structure
            return {
                "success": True,
                "status": response.get("status", "created"),
                "instagramAccountId": instagram_id
            }
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return {"success": False, "error": {"message": error_msg, "user_id": user_id}}

# Legacy function - still supported but unified function is preferred
async def store_instagram_posts_bulk(
    user_id: str,
    instagram_account_id: str,
    posts: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Store Instagram posts in bulk for a user (legacy function).
    Use store_unified_instagram_posts for new implementations.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        posts: List of post dictionaries
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    if not posts or not isinstance(posts, list):
        return {"success": False, "error": {"message": "No posts provided or invalid format", "user_id": user_id}}

    try:
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/posts/bulk",
            method="POST",
            args={
                "instagramAccountId": instagram_account_id,
                "posts": posts
            }
        )
        if response.get("success"):
            return {"success": True, "data": response.get("data", {})}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error storing Instagram posts for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

# Legacy function - still supported but unified function is preferred
async def store_instagram_post(
    user_id: str,
    instagram_account_id: str,
    post_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store a single Instagram post for a user (legacy function).
    Use store_unified_instagram_posts for new implementations.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        post_data: Post data dictionary
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    if not post_data or not isinstance(post_data, dict):
        return {"success": False, "error": {"message": "No post data provided or invalid format", "user_id": user_id}}

    if not post_data.get("id"):
        return {"success": False, "error": {"message": "Post ID is required", "user_id": user_id}}

    try:
        # Use the dedicated single post endpoint
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/posts/single",
            method="POST",
            args={
                "instagramAccountId": instagram_account_id,
                "postData": post_data
            }
        )
        if response.get("success"):
            return {"success": True, "data": {
                "status": response.get("status"),
                "postId": response.get("postId"),
                "internalId": response.get("internalId")
            }}
        return {"success": False, "error": {"message": response.get("error", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error storing Instagram post for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_all_instagram_posts(user_id: str) -> Dict[str, Any]:
    """
    Get all Instagram posts for a user.
    
    Args:
        user_id: The user ID to fetch posts for
        
    Returns:
        Response containing all posts for the user
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/posts/all", method="GET", args={})
        if response.get("success"):
            return {"success": True, "data": response.get("data", [])}
        logger.error("Error from Convex: %s", response.get("message"))
        return {"success": False, "error": {"message": response.get("message"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error fetching all Instagram posts for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_instagram_post(user_id: str, post_id: str) -> Dict[str, Any]:
    """
    Get a single Instagram post by ID for a user.
    In the new schema, insights and comments are embedded within the post data.
    
    Args:
        user_id: The user ID
        post_id: The Instagram post ID
        
    Returns:
        Response containing the post data with embedded insights and comments
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/post/{post_id}", method="GET", args={})
        # Debug: Log the raw HTTP response from Convex
        import json as _json
        import logging as _logging
        _logging.getLogger(__name__).debug(f"[CONVEX_API] Raw HTTP response for post ID {post_id}: {_json.dumps(response, indent=2)[:2000]}")
        if response.get("success"):
            post = response.get("data", {}).get("post", {})
            return {"success": True, "post": post}
        logger.error("Error from Convex: %s", response.get("message"))
        return {"success": False, "error": {"message": response.get("message"), "user_id": user_id, "post_id": post_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram post {post_id} for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id, "post_id": post_id}}

async def store_instagram_post_analysis(
    user_id: str,
    post_id: str,
    analysis_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store Instagram post analysis data directly in instagramPosts table.
    
    Args:
        user_id: User ID (for compatibility/auditing)
        post_id: Instagram post ID
        analysis_data: Analysis data from the agent
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/posts/{post_id}/analysis", 
            method="POST", 
            args={"analysisData": analysis_data}
        )
        if response.get("success"):
            return {"success": True, "data": response.get("data", {})}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error storing Instagram post analysis for post {post_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "post_id": post_id}}

async def store_instagram_tracker_analysis(
    user_id: str,
    instagram_account_id: str,
    analysis: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store Instagram tracker analysis in Convex.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        analysis: Analysis data from the agent
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    args = {
        "userId": user_id,
        "instagramAccountId": instagram_account_id,
        "analysis": analysis,
    }

    try:
        response = await call_convex_api("api/instagram/tracker_analysis", method="POST", args=args)
        if response.get("success"):
            return {"success": True, "data": response.get("data", {})}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error storing Instagram tracker analysis for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_instagram_tracker_analysis(
    user_id: str,
    instagram_account_id: str
) -> Dict[str, Any]:
    """
    Get Instagram tracker analysis from Convex.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        
    Returns:
        Response containing the analysis data if successful
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(
            f"api/instagram/tracker_analysis",
            method="GET",
            args={
                "userId": user_id,
                "instagramAccountId": instagram_account_id
            }
        )
        if response.get("success"):
            return {"success": True, "data": response.get("data", {})}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram tracker analysis for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def store_instagram_batch_analysis(
    user_id: str,
    instagram_account_id: str,
    insights: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store Instagram batch analysis insights in Convex.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        insights: Batch analysis insights data from the agent
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    args = {
        "userId": user_id,
        "instagramAccountId": instagram_account_id,
        "insights": insights,
    }

    try:
        response = await call_convex_api("api/instagram/batch_analysis", method="POST", args=args)
        if response.get("success"):
            return {"success": True, "data": response.get("data", {})}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error storing Instagram batch analysis for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_instagram_batch_analysis(
    user_id: str,
    instagram_account_id: str
) -> Dict[str, Any]:
    """
    Get Instagram batch analysis results for a user and account.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        
    Returns:
        Response containing the batch analysis data if successful
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(
            f"/api/instagram/batch_analysis?userId={user_id}&instagramAccountId={instagram_account_id}",
            method="GET",
            args={}
        )
        
        if response.get("success"):
            return {"success": True, "data": response.get("data")}
        else:
            error_msg = response.get("error", "Unknown error from Convex")
            logger.error("Error from Convex: %s", error_msg)
            return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram batch analysis for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def update_instagram_batch_analysis_status(
    user_id: str,
    instagram_account_id: str,
    task_id: str,
    status: str,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    progress: Optional[float] = None,
    error: Optional[str] = None,
    results: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Update the status of an Instagram batch analysis task.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        task_id: Unique task identifier
        status: Current status ('processing', 'completed', 'failed')
        started_at: When the task started (ISO string)
        completed_at: When the task completed (ISO string)
        progress: Progress percentage (0-100)
        error: Error message if failed
        results: Analysis results if completed
        
    Returns:
        Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    # Prepare status update data
    status_data: Dict[str, Any] = {
        "status": status,
        "task_id": task_id
    }
    
    if started_at is not None:
        status_data["started_at"] = started_at
    if completed_at is not None:
        status_data["completed_at"] = completed_at
    if progress is not None:
        status_data["progress"] = float(progress)
    if error is not None:
        status_data["error"] = error

    args = {
        "userId": user_id,
        "instagramAccountId": instagram_account_id,
        "statusUpdate": status_data
    }
    
    # If we have results, include them
    if results is not None:
        args["insights"] = results

    try:
        response = await call_convex_api(
            "/api/instagram/batch_analysis_status",
            method="POST",
            args=args
        )
        
        if response.get("success"):
            return {"success": True, "data": response.get("data")}
        else:
            error_msg = response.get("error", "Unknown error from Convex")
            logger.error("Error updating Instagram batch analysis status: %s", error_msg)
            return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error updating Instagram batch analysis status for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def store_instagram_webhook_event(
    user_id: str,
    instagram_account_id: str,
    event_type: str,
    event_data: Dict[str, Any],
    timestamp: int,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Store Instagram webhook event in Convex."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        response = await client.post(
            f"{CONVEX_HTTP_URL}/api/instagram/webhook/event",
            json={
                "userId": user_id,
                "instagramAccountId": instagram_account_id,
                "eventType": event_type,
                "eventData": event_data,
                "timestamp": timestamp,
            }
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error storing webhook event: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def get_instagram_account_by_instagram_id(
    instagram_account_id: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Get Instagram account by Instagram ID."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        response = await client.get(
            f"{CONVEX_HTTP_URL}/api/instagram/account/{instagram_account_id}"
        )
        response.raise_for_status()
        result = response.json()
        
        if result.get("success") and result.get("account"):
            return {"success": True, "data": result["account"]}
        else:
            return {"success": False, "error": "Account not found"}
    except Exception as e:
        logger.error(f"Error getting Instagram account by ID: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def store_webhook_subscription(
    user_id: str,
    instagram_account_id: str,
    subscribed_fields: List[str],
    subscription_status: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Store webhook subscription status in Convex."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        response = await client.post(
            f"{CONVEX_HTTP_URL}/storeWebhookSubscription",
            json={
                "userId": user_id,
                "instagramAccountId": instagram_account_id,
                "subscribedFields": subscribed_fields,
                "subscriptionStatus": subscription_status,
            }
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error storing webhook subscription: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def get_webhook_subscription(
    user_id: str,
    instagram_account_id: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Get webhook subscription status from Convex."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        response = await client.post(
            f"{CONVEX_HTTP_URL}/getWebhookSubscription",
            json={
                "userId": user_id,
                "instagramAccountId": instagram_account_id,
            }
        )
        response.raise_for_status()
        result = response.json()
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error getting webhook subscription: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def store_instagram_story_insights(
    user_id: str,
    instagram_account_id: str,
    media_id: str,
    insights: Dict[str, Any],
    webhook_timestamp: Optional[int] = None,
    story_data: Optional[Dict[str, Any]] = None,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Store Instagram story insights in Convex."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        if webhook_timestamp is None:
            webhook_timestamp = int(time.time() * 1000)
        
        response = await client.post(
            f"{CONVEX_HTTP_URL}/api/instagram/story/insights",
            json={
                "userId": user_id,
                "instagramAccountId": instagram_account_id,
                "mediaId": media_id,
                "insights": insights,
                "webhookTimestamp": webhook_timestamp,
                **({"storyData": story_data} if story_data else {})
            }
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error storing story insights: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def get_instagram_story_insights(
    user_id: str,
    instagram_account_id: Optional[str] = None,
    media_id: Optional[str] = None,
    limit: Optional[int] = None,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Get Instagram story insights from Convex."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        payload = {"userId": user_id}
        if instagram_account_id:
            payload["instagramAccountId"] = instagram_account_id
        if media_id:
            payload["mediaId"] = media_id
        if limit:
            payload["limit"] = str(limit)
        
        response = await client.post(
            f"{CONVEX_HTTP_URL}/getInstagramStoryInsights",
            json=payload
        )
        response.raise_for_status()
        result = response.json()
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error getting story insights: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def get_webhook_engagement_summary(
    user_id: str,
    instagram_account_id: str,
    days: Optional[int] = None,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Get engagement summary from webhook data."""
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        payload = {
            "userId": user_id,
            "instagramAccountId": instagram_account_id
        }
        if days:
            payload["days"] = str(days)
        
        response = await client.post(
            f"{CONVEX_HTTP_URL}/getWebhookEngagementSummary",
            json=payload
        )
        response.raise_for_status()
        result = response.json()
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error getting engagement summary: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def get_instagram_accounts(user_id: str) -> Dict[str, Any]:
    """
    Get all Instagram accounts for a user.
    
    Args:
        user_id: Convex user ID
        
    Returns:
        Response containing the Instagram accounts if successful
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        response = await call_convex_api(f"api/users/{user_id}/instagram/accounts", method="GET", args={})
        if response.get("success"):
            accounts = response.get("data", {}).get("accounts", [])
            if not accounts:
                logger.warning("No Instagram accounts found for user %s", user_id)
                return {"success": False, "error": {"message": "No Instagram accounts found", "user_id": user_id}}
            return {"success": True, "data": accounts}
        logger.error("Error from Convex: %s", response.get("message"))
        return {"success": False, "error": {"message": response.get("message"), "user_id": user_id}}
    except Exception as e:
        logger.error(f"Error fetching Instagram accounts for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_instagram_posts_by_user_id(
    user_id: str,
    limit: Optional[int] = None,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """
    Get Instagram posts for a user with optional limit.
    
    Args:
        user_id: Convex user ID
        limit: Optional limit on number of posts to return
        client: Optional httpx client for reuse
        
    Returns:
        Response containing the Instagram posts if successful
    """
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        payload = {"userId": user_id}
        if limit:
            payload["limit"] = str(limit)
        
        response = await client.post(
            f"{CONVEX_HTTP_URL}/getInstagramPostsByUserId",
            json=payload
        )
        response.raise_for_status()
        result = response.json()
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error getting posts by user ID: {e}")
        return {"success": False, "error": str(e)}
    finally:
        if should_close:
            await client.aclose()

async def update_instagram_account_pagination(
    user_id: str,
    instagram_account_id: str,
    next_url: Optional[str],
    has_more_posts: bool,
    total_posts_fetched: int
) -> Dict[str, Any]:
    """
    Update Instagram account pagination information in the instagramAccounts table.
    This function updates the pagination state for lazy loading functionality.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        next_url: Instagram's next URL for pagination (can be None if no more posts)
        has_more_posts: Boolean indicating if there are more posts to fetch
        total_posts_fetched: Total number of posts fetched so far
        
    Returns:
        Response indicating success or failure
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        # Call the Convex mutation to update account pagination
        response = await call_convex_api(
            "api/instagram/pagination/update",
            method="POST",
            args={
                "userId": user_id,
                "instagramAccountId": instagram_account_id,
                "nextUrl": next_url,
                "hasMorePosts": has_more_posts,
                "totalPostsFetched": total_posts_fetched,
            }
        )
        
        if response.get("success"):
            logger.info(f"Successfully updated pagination for user {user_id}, account {instagram_account_id}")
            return {"success": True, "data": response.get("data", {})}
        else:
            error_msg = response.get("message", "Unknown error from Convex")
            logger.error(f"Failed to update pagination: {error_msg}")
            return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
            
    except Exception as e:
        logger.error(f"Error updating Instagram account pagination for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}


async def get_instagram_queue_status(
    user_id: str,
    instagram_account_id: str
) -> Dict[str, Any]:
    """
    Get Instagram queue status (number of posts in queue) from Convex.
    This function wraps the Convex query with proper error handling and logging.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        
    Returns:
        Response containing queue status with queueCount
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        logger.info(f"[get_instagram_queue_status] Fetching queue status for user {user_id}, account {instagram_account_id}")
        
        # Call the Convex query to get queue status
        response = await call_convex_api(
            "api/instagram/queue/status",
            method="POST",
            args={
                "userId": user_id,
                "instagramAccountId": instagram_account_id
            }
        )
        
        if response.get("success"):
            convex_data = response.get("data", {})
            queue_count = convex_data.get("queueCount", 0)
            logger.info(f"[get_instagram_queue_status] Successfully fetched queue status: {queue_count} posts in queue")
            return {"success": True, "data": {"queueCount": queue_count}}
        else:
            error_msg = response.get("message", "Unknown error from Convex")
            logger.error(f"[get_instagram_queue_status] Failed to fetch queue status: {error_msg}")
            return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
            
    except Exception as e:
        logger.error(f"[get_instagram_queue_status] Exception while fetching queue status for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def append_comment_to_instagram_post(
    media_id: str,
    new_comment: Dict[str, Any],
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """
    Append a new comment to an Instagram post using only the media ID.
    This function is used for webhook processing where we only have the media ID.
    
    Args:
        media_id: The media ID from the webhook (this is the post ID)
        new_comment: Comment data to append
        client: Optional HTTP client
        
    Returns:
        Dict with success status and result details
    """
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        logger.info(f"Appending comment to Instagram post with media_id: {media_id}")
        logger.info(f"New comment data: {new_comment}")
        
        # Call the Convex mutation to append comment
        convex_url = os.getenv("CONVEX_URL")
        if not convex_url:
            return {"success": False, "error": "CONVEX_URL not configured"}
        
        mutation_url = f"{convex_url}/api/instagram/post/comments/append"
        
        payload = {
            "mediaId": media_id,
            "newComment": new_comment
        }
        
        logger.info(f"Calling Convex mutation: {mutation_url}")
        logger.info(f"Payload: {payload}")
        
        response = await client.post(mutation_url, json=payload)
        response.raise_for_status()
        
        result = response.json()
        logger.info(f"Convex mutation result: {result}")
        
        if result.get("success"):
            logger.info(f"Successfully appended comment to post {media_id}")
            return {
                "success": True,
                "postId": result.get("postId"),
                "commentId": result.get("commentId"),
                "status": result.get("status")
            }
        else:
            logger.error(f"Failed to append comment to post {media_id}: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Unknown error from Convex")
            }
            
    except httpx.HTTPStatusError as e:
        error_msg = f"HTTP error appending comment: {e.response.status_code} - {e.response.text}"
        logger.error(error_msg)
        return {"success": False, "error": error_msg}
    except Exception as e:
        error_msg = f"Error appending comment to post: {str(e)}"
        logger.error(error_msg)
        return {"success": False, "error": error_msg}
    finally:
        if should_close:
            await client.aclose()

async def patch_instagram_account_fields(
    user_id: str,
    instagram_account_id: str,
    update_fields: dict
) -> dict:
    """
    Patch only the provided fields in the user's instagramAccounts document in Convex.
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        update_fields: Dict of fields to update (only these will be changed)
    Returns:
        Response from Convex: { success: bool, patched_fields: list, error?: str }
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}
    if not update_fields or not isinstance(update_fields, dict):
        return {"success": False, "error": {"message": "No update fields provided or invalid format"}}
    try:
        # PATCH endpoint (if available) or use a mutation
        # We'll POST to a custom mutation endpoint for patching
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/profile/patch",
            method="POST",
            args={
                "instagramAccountId": instagram_account_id,
                "updateFields": update_fields
            }
        )
        if response.get("success"):
            return {"success": True, "patched_fields": list(update_fields.keys())}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id}}
    except Exception as e:
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def patch_instagram_post_fields(
    user_id: str,
    instagram_account_id: str,
    post_id: str,
    update_fields: dict
) -> dict:
    """
    Patch only the provided fields in the user's instagramPosts document in Convex.
    For queue table patching, use patch_instagram_queue_post_fields instead.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        post_id: Instagram post ID
        update_fields: Dict of fields to update (only these will be changed)
    Returns:
        Response from Convex: { success: bool, patched_fields: list, error?: str }
    """
    from app.config import CONVEX_HTTP_URL
    from .base import call_convex_api
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}
    if not update_fields or not isinstance(update_fields, dict):
        return {"success": False, "error": {"message": "No update fields provided or invalid format"}}
    try:
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/post/{post_id}/patch",
            method="POST",
            args={
                "instagramAccountId": instagram_account_id,
                "updateFields": update_fields
            }
        )
        if response.get("success"):
            return {"success": True, "patched_fields": list(update_fields.keys())}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id, "post_id": post_id}}
    except Exception as e:
        return {"success": False, "error": {"message": str(e), "user_id": user_id, "post_id": post_id}}

async def patch_instagram_queue_post_fields(
    user_id: str,
    instagram_account_id: str,
    post_id: str,
    update_fields: dict
) -> dict:
    """
    Patch only the provided fields in the user's instagramPostsQueue document in Convex.
    This is specifically for posts stored in the queue table.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        post_id: Instagram post ID
        update_fields: Dict of fields to update (only these will be changed)
    Returns:
        Response from Convex: { success: bool, patched_fields: list, error?: str }
    """
    from app.config import CONVEX_HTTP_URL
    from .base import call_convex_api
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}
    if not update_fields or not isinstance(update_fields, dict):
        return {"success": False, "error": {"message": "No update fields provided or invalid format"}}
    try:
        response = await call_convex_api(
            f"api/users/{user_id}/instagram/queue/{post_id}/patch",
            method="POST",
            args={
                "instagramAccountId": instagram_account_id,
                "updateFields": update_fields
            }
        )
        if response.get("success"):
            return {"success": True, "patched_fields": list(update_fields.keys())}
        return {"success": False, "error": {"message": response.get("message", "Unknown error"), "user_id": user_id, "post_id": post_id}}
    except Exception as e:
        return {"success": False, "error": {"message": str(e), "user_id": user_id, "post_id": post_id}}

async def get_instagram_account_pagination(
    user_id: str,
    instagram_account_id: str
) -> Dict[str, Any]:
    """
    Get Instagram account pagination information from the instagramAccounts table.
    This function retrieves the pagination state for infinite scroll functionality.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        
    Returns:
        Response containing pagination info with nextUrl, hasMorePosts, totalPostsFetched
    """
    if not CONVEX_HTTP_URL:
        return {"success": False, "error": {"message": "CONVEX_HTTP_URL environment variable not set"}}

    try:
        logger.info(f"[get_instagram_account_pagination] Fetching pagination info for user {user_id}, account {instagram_account_id}")
        
        # Call the Convex query to get pagination info
        response = await call_convex_api(
            "api/instagram/pagination/get",
            method="POST",
            args={
                "userId": user_id,
                "instagramAccountId": instagram_account_id
            }
        )
        
        # DEBUG: Log exact response structure
        logger.info(f"[get_instagram_account_pagination] Full response received: {response}")
        
        if response.get("success"):
            convex_data = response.get("data", {})
            logger.info(f"[get_instagram_account_pagination] Extracted convex_data: {convex_data}")
            
            # Handle double-wrapping: convex_data has { "success": true, "data": {...} }
            actual_pagination = convex_data.get("data", {})
            logger.info(f"[get_instagram_account_pagination] Extracted actual_pagination: {actual_pagination}")
            
            pagination_info = {
                "nextUrl": actual_pagination.get("nextUrl"),
                "hasMorePosts": actual_pagination.get("hasMorePosts", False),
                "totalPostsFetched": actual_pagination.get("totalPostsFetched", 0)
            }
            logger.info(f"[get_instagram_account_pagination] Built pagination_info: {pagination_info}")
            return {"success": True, "data": pagination_info}
        else:
            error_msg = response.get("message", "Unknown error from Convex")
            logger.error(f"[get_instagram_account_pagination] Failed to fetch pagination info: {error_msg}")
            return {"success": False, "error": {"message": error_msg, "user_id": user_id}}
            
    except Exception as e:
        logger.error(f"[get_instagram_account_pagination] Exception while fetching pagination info for user {user_id}: {str(e)}")
        return {"success": False, "error": {"message": str(e), "user_id": user_id}}

async def get_existing_post_ids(
    user_id: str,
    instagram_account_id: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """
    Get a list of existing post IDs for the given user and Instagram account.
    
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        client: Optional httpx client
        
    Returns:
        Dict with success status and list of existing post IDs
    """
    url = f"{CONVEX_HTTP_URL}/api/instagram/existing-post-ids"
    payload = {
        "userId": user_id,
        "instagramAccountId": instagram_account_id
    }
    
    should_close_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=30.0)
    
    try:
        response = await client.post(url, json=payload)
        
        if response.status_code == 200:
            data = response.json()
            return {
                "success": True,
                "data": data.get("data", [])
            }
        else:
            error_msg = f"HTTP {response.status_code}: {response.text}"
            logger.error(f"Error getting existing post IDs: {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
    except Exception as e:
        logger.error(f"Exception in get_existing_post_ids: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }
    finally:
        if should_close_client and client is not None:
            await client.aclose()
