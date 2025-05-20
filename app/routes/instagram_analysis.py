from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.instagram.runner import run_agent, analyze_post
from app.convex_toolkit.api.insta_convex import get_instagram_tokens

router = APIRouter(
    prefix="/instagram",
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

@router.get("/analytics")
async def get_instagram_analytics(user_id: str = Query(..., description="User ID to fetch analytics for")):
    """
    Fetches and analyzes Instagram data for the specified user.
    The function retrieves access token from Convex, fetches Instagram data, then runs analysis.
    
    Args:
        user_id: Convex user ID to fetch token and analyze Instagram data for
    
    Returns:
        Analysis results from Instagram agent
    """
    try:
        token_data = get_instagram_tokens(user_id)
        logger.info(token_data)
        if not token_data or "accessToken" not in token_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail="Instagram token not found for this user"
            )
        
        access_token = token_data["accessToken"]
        
        # 2. Set up the access token for downstream fetches
        import os
        os.environ["INSTAGRAM_ACCESS_TOKEN"] = access_token

        # 3. Run the Instagram user analysis agent using the runner
        analysis = await run_agent(agent_type="user")

        return {
            "status": "success",
            "user_id": user_id,
            "analysis": analysis
        }
    except HTTPException as he:
        # Re-raise HTTP exceptions
        raise he
    except Exception as e:
        logger.error(f"Error fetching Instagram analytics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=str(e)
        )

class PostAnalysisRequest(BaseModel):
    """Request model for Instagram post analysis"""
    post_id: str = Field(..., description="The Instagram post ID to analyze")
    user_id: str = Field(..., description="The user ID for authentication")

@router.post("/analyze")
async def analyze_instagram_post_endpoint(
    request: PostAnalysisRequest = Body(...)
):
    """
    Analyze an Instagram post and return insights.
    
    Args:
        request: Contains post ID and user ID
        
    Returns:
        Analysis of the Instagram post
    """
    try:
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
        
        return {
            "status": "success",
            "analysis": analysis
        }
        
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error analyzing Instagram post: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=f"Failed to analyze Instagram post: {str(e)}"
        )