"""
Content Hub API routes for generating cross-platform remix insights.
"""

import logging
import time
import asyncio
from fastapi import APIRouter, HTTPException, Depends, Request, status
from app.agents.content_hub_agent import generate_content_hub_insight, ContentHubRequest, CrossPlatformInsightResponse
from app.convex_toolkit.api.content_hub_convex import save_content_hub_insight

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/content_hub", tags=["content_hub"])


def get_user_id(request: Request) -> str:
    """Extract user ID from request state set by rate limiter middleware."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id


@router.post("/generate", response_model=CrossPlatformInsightResponse)
async def generate_content_hub_insights_endpoint(
    request: ContentHubRequest,
    user_id: str = Depends(get_user_id)
):
    """
    Generate cross-platform remix insights for a user based on their Instagram, YouTube, and Gmail data.
    
    This endpoint:
    1. Validates that at least 2 platforms are connected
    2. Fetches data from connected platforms (Instagram posts, YouTube analyses, Gmail threads)
    3. Uses AI to generate cross-platform content remix opportunities
    4. Returns platform-specific hooks, formats, and CTAs
    5. Saves the insight to the database for future reference
    """
    logger.error(f"🔥 CONTENT HUB GENERATE ENDPOINT HIT! User: {user_id}")
    start_time = time.time()
    
    try:
        # Validate user ID matches request
        if request.user_id != user_id:
            raise HTTPException(status_code=403, detail="User ID mismatch")
        
        logger.info(f"Generating content hub insight for user {user_id}")
        
        # Generate the insight
        response = await generate_content_hub_insight(request)
        
        logger.info(f"CONTENT_HUB_DEBUG: Response received - status: {response.status}")
        logger.info(f"CONTENT_HUB_DEBUG: Response error: {getattr(response, 'error', 'None')}")
        logger.info(f"CONTENT_HUB_DEBUG: Response has insight: {hasattr(response, 'insight') and response.insight is not None}")
        
        # If successful, save the insight to the database
        if response.status == "success" and response.insight:
            logger.info(f"Generated insight successfully for user {user_id}, proceeding to save")
        elif response.status == "error":
            logger.warning(f"Content hub insight generation returned error for user {user_id}: {response.error}")
            # Return the error response as-is, don't try to save
            processing_time = time.time() - start_time
            logger.info(f"Content hub insight request completed with error for user {user_id} in {processing_time:.2f}s")
            return response
        
        # Only proceed with saving if we have a successful response
        if response.status == "success" and response.insight:
            try:
                # Convert the insight to a dictionary for storage
                insight_dict = {
                    "remix_insight": response.insight.remix_insight,
                    "youtube_hook": response.insight.youtube_hook,
                    "youtube_format": response.insight.youtube_format,
                    "youtube_cta": response.insight.youtube_cta,
                    "instagram_hook": response.insight.instagram_hook,
                    "instagram_format": response.insight.instagram_format,
                    "instagram_cta": response.insight.instagram_cta,
                    "gmail_hook": response.insight.gmail_hook,
                    "gmail_format": response.insight.gmail_format,
                    "gmail_cta": response.insight.gmail_cta,
                    "smartnote_summary": response.insight.smartnote_summary,
                    "conversation_starter": response.insight.conversation_starter,
                }
                
                logger.info(f"Attempting to save content hub insight for user {user_id}")
                logger.debug(f"Insight dict keys: {list(insight_dict.keys())}")
                
                # Save to database and wait for completion
                save_result = await save_content_hub_insight(user_id, insight_dict)
                
                logger.info(f"Save result received: {save_result}")
                
                if save_result.get("success"):
                    insight_id = save_result.get("insightId")
                    logger.info(f"Content hub insight successfully saved for user {user_id} with ID: {insight_id}")
                else:
                    save_error = save_result.get("error", "Unknown save error")
                    logger.error(f"Failed to save content hub insight for user {user_id}: {save_error}")
                    # Log the full save result for debugging
                    logger.error(f"Full save result: {save_result}")
                
            except Exception as save_error:
                logger.error(f"Exception while saving content hub insight for user {user_id}: {str(save_error)}")
                import traceback
                logger.error(f"Save exception traceback: {traceback.format_exc()}")
                # Don't fail the request if saving fails
        
        processing_time = time.time() - start_time
        logger.info(f"Content hub insight request completed for user {user_id} in {processing_time:.2f}s")
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating content hub insight for user {user_id}: {str(e)}")
        
        processing_time = time.time() - start_time
        
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate content hub insight: {str(e)}"
        )


@router.get("/latest")
async def get_latest_content_hub_insight(
    user_id: str = Depends(get_user_id)
):
    """
    Get the most recent content hub insight for the authenticated user.
    """
    try:
        from app.convex_toolkit.api.content_hub_convex import get_latest_content_hub_insight
        
        logger.info(f"Fetching latest content hub insight for user {user_id}")
        
        result = await get_latest_content_hub_insight(user_id)
        
        if result.get("success"):
            return result
        else:
            logger.error(f"Failed to fetch latest content hub insight for user {user_id}: {result.get('error')}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch latest insight: {result.get('error')}"
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching latest content hub insight for user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch latest insight: {str(e)}"
        )


@router.get("/history")
async def get_content_hub_insights_history(
    user_id: str = Depends(get_user_id)
):
    """
    Get the content hub insights history for the authenticated user.
    """
    try:
        from app.convex_toolkit.api.content_hub_convex import get_content_hub_insights
        
        logger.info(f"Fetching content hub insights history for user {user_id}")
        
        result = await get_content_hub_insights(user_id)
        
        if result.get("success"):
            return result
        else:
            logger.error(f"Failed to fetch content hub insights history for user {user_id}: {result.get('error')}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to fetch insights history: {result.get('error')}"
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching content hub insights history for user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch insights history: {str(e)}"
        ) 