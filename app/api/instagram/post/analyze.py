from fastapi import APIRouter, Depends, HTTPException, Request
from typing import Dict, Any, Optional
import os
import logging
from pydantic import BaseModel
from app.agents.instagram.instagram_post import analyze_instagram_post
from app.models.instagram import MediaDataAnalysis
from app.instagram_toolkit.fetch_media_by_id import fetch_media_by_id, fetch_media_insights, fetch_media_comments

class AnalyzePostRequest(BaseModel):
    user_id: str
    post_id: str

router = APIRouter()

# Configure logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

@router.post("/analyze")
async def analyze_post(
    request: Request,
    analyze_request: AnalyzePostRequest,
) -> Dict[str, Any]:
    user_id = analyze_request.user_id
    post_id = analyze_request.post_id
    # Get authenticated user_id from middleware
    authenticated_user_id = request.state.user_id if hasattr(request.state, 'user_id') else None
    logger.info(f"Received request: user_id={user_id}, post_id={post_id}, authenticated_user_id={authenticated_user_id}")

    if not user_id:
        logger.error("Validation failed: user_id is required")
        raise HTTPException(status_code=400, detail="user_id is required")
    if not post_id:
        logger.error("Validation failed: post_id is required")
        raise HTTPException(status_code=400, detail="post_id is required")
    if not authenticated_user_id:
        logger.error("No authenticated user_id found in request context")
        raise HTTPException(status_code=401, detail="Unauthorized: No authenticated user")

    try:
        # Fetch media data by ID
        logger.info(f"Fetching media data for post_id={post_id}")
        media_data = await fetch_media_by_id(post_id, user_id)
        if "error" in media_data:
            logger.error(f"Error fetching media data: {media_data['error']['message']}")
            raise HTTPException(status_code=400, detail=media_data["error"]["message"])

        # Fetch media insights
        # media_insights = await fetch_media_insights(post_id, user_id)
        # if "error" in media_insights:
        #     logger.warning(f"Could not fetch media insights for post {post_id}: {media_insights['error']['message']}")
        #     media_insights = {}

        # Fetch media comments
        # media_comments = await fetch_media_comments(post_id, user_id)
        # if "error" in media_comments:
        #     logger.warning(f"Could not fetch media comments for post {post_id}: {media_comments['error']['message']}")
        #     media_comments = {}

        # Prepare post data and metrics for analysis
        post_data = media_data
        metrics = {
            # "insights": media_insights,
            # "comments": media_comments
        }

        # Analyze the post
        logger.info(f"Analyzing post: {post_id}")
        analysis = await analyze_instagram_post(
            post_data=post_data,
            metrics=metrics
        )

        # Format the analysis for display
        formatted_analysis = analysis.format_for_display()
        logger.info(f"Analysis completed for post_id={post_id}")
        
        # Return just the formatted analysis
        return {
            "success": True,
            "post_id": post_id,
            "user_id": user_id,
            "analysis": formatted_analysis
        }

    except HTTPException as http_ex:
        logger.error(f"HTTP error: status_code={http_ex.status_code}, detail={http_ex.detail}")
        raise http_ex

    except Exception as e:
        logger.exception(f"Unexpected error analyzing post {post_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error analyzing Instagram post: {str(e)}"
        )