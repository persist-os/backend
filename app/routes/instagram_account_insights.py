"""
Instagram Account Insights API

This module provides endpoints for analyzing Instagram account data and generating insights
about content performance, trends, and optimization opportunities.

This endpoint leverages the existing batch analysis functionality to avoid code duplication.
"""

from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
import logging

router = APIRouter(
    prefix="/instagram",
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class AccountInsightsRequest(BaseModel):
    """Request model for Instagram account insights."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    instagram_account_id: str = Field(..., description="The Instagram account ID to analyze. Required for insights generation.")
    max_posts: Optional[int] = Field(50, description="Maximum number of posts to analyze. Defaults to 50. Use a large number like 1000 for all posts.")
    include_stories: Optional[bool] = Field(True, description="Whether to include stories in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all post analyses, even if they exist.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "instagram_account_id": "account123",
                    "max_posts": 20,
                    "include_stories": True,
                    "include_comments": True,
                    "force_refresh": False
                }
            ]
        }
    }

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
        
        # Import and use the batch analysis functionality directly
        from app.routes.instagram_batch_analysis import batch_analyze_instagram_posts, BatchAnalysisRequest
        
        # Create a batch analysis request with the same parameters
        batch_request = BatchAnalysisRequest(
            user_id=request.user_id,
            instagram_account_id=request.instagram_account_id,
            max_posts=request.max_posts,
            include_stories=request.include_stories,
            include_comments=request.include_comments
        )
        
        # Use the existing batch analysis logic
        result = await batch_analyze_instagram_posts(batch_request, request_obj)
        
        # Handle the case where batch analysis returns a JSONResponse (error case)
        if hasattr(result, 'status_code'):
            # It's a JSONResponse object, return it directly 
            return result
        
        # Add account context to the result (only if it's a dict)
        if isinstance(result, dict) and result.get("status") == "success":
            # Store the batch analysis insights in the correct table
            from app.convex_toolkit.api.insta_convex import store_instagram_batch_analysis
            
            try:
                store_result = await store_instagram_batch_analysis(
                    user_id=request.user_id,
                    instagram_account_id=request.instagram_account_id,
                    insights=result["data"]
                )
                logger.info(f"Stored batch analysis insights: {store_result}")
            except Exception as e:
                logger.warning(f"Failed to store batch analysis insights: {str(e)}")
            
            result["instagram_account_id"] = request.instagram_account_id
            logger.info(f"Successfully generated insights for Instagram account {request.instagram_account_id}")
        
        # Return the result directly (it's already in the correct format)
        return result
        
    except HTTPException:
        # Re-raise HTTP exceptions as they already have proper status codes
        raise
    except Exception as e:
        error_msg = f"An unexpected error occurred during account analysis: {str(e)}"
        logger.error(f"Error generating insights for Instagram account {request.instagram_account_id}: {error_msg}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 