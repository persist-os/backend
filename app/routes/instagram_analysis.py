from fastapi import APIRouter, HTTPException, status, Body
import logging
from typing import Optional
from pydantic import BaseModel, Field
from app.agents.instagram.runner import analyze_post, user_analytics
from app.utility.json_to_markdown import clean_instagram_post_insights, clean_instagram_activity_insights

router = APIRouter(
    prefix="/instagram",
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

class AnalyticsRequest(BaseModel):
    """Request model for Instagram analytics"""
    user_id: str = Field(..., description="The user ID for authentication")
    format: Optional[str] = Field(default="json", description="Response format: 'json', 'markdown', or 'both'")

class PostAnalysisRequest(BaseModel):
    """Request model for Instagram post analysis"""
    post_id: str = Field(..., description="The Instagram post ID to analyze")
    user_id: str = Field(..., description="The user ID for authentication")
    format: Optional[str] = Field(default="json", description="Response format: 'json', 'markdown', or 'both'")

@router.post("/analytics")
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
        
        # Add markdown version if requested
        if request.format in ["markdown", "both"]:
            try:
                # Pass the analysis data to markdown conversion
                markdown_content = clean_instagram_activity_insights(
                    analysis_data=analysis_data
                )
                
                logger.debug(f"Generated Instagram activity markdown: {markdown_content[:200]}...")
                
                if request.format == "markdown":
                    return {"status": "success", "markdown": markdown_content}
                else:  # both
                    response_data["markdown"] = markdown_content
            except Exception as e:
                logger.error(f"Markdown conversion failed for Instagram activity: {str(e)}")
                
                # For markdown-only requests, return the error instead of falling back to JSON
                if request.format == "markdown":
                    return {
                        "status": "error", 
                        "error": f"Markdown conversion failed: {str(e)}",
                        "fallback_data": analysis_data
                    }
                # For "both" requests, continue with just JSON
        
        return response_data
        
    except HTTPException as he:
        # Re-raise HTTP exceptions
        raise he
    except Exception as e:
        logger.error(f"Error fetching Instagram analytics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=str(e)
        )

@router.post("/analyze")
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
        logger.info(f"DEBUG: Converted analysis data keys: {list(analysis_data.keys()) if analysis_data else 'No data'}")
        
        # Prepare response based on requested format (following YouTube pattern)
        response_data = {"status": "success", "data": analysis_data}
        
        # Add markdown version if requested
        if request.format in ["markdown", "both"]:
            logger.info(f"DEBUG: Attempting markdown conversion for format: {request.format}")
            try:
                # Use the converted dictionary for markdown conversion
                markdown_content = clean_instagram_post_insights(analysis_data)
                
                logger.info(f"DEBUG: Markdown generated successfully, length: {len(markdown_content)}")
                logger.debug(f"Generated Instagram post markdown: {markdown_content[:200]}...")
                
                if request.format == "markdown":
                    return {"status": "success", "markdown": markdown_content}
                else:  # both
                    response_data["markdown"] = markdown_content
                    logger.info(f"DEBUG: Added markdown to response_data. Keys now: {list(response_data.keys())}")
            except Exception as e:
                logger.error(f"ERROR: Markdown conversion failed for Instagram post: {str(e)}")
                logger.error(f"ERROR: Exception type: {type(e)}")
                import traceback
                logger.error(f"ERROR: Full traceback: {traceback.format_exc()}")
                logger.error(f"ERROR: Analysis data that failed: {analysis_data}")
                
                # For markdown-only requests, return the error instead of falling back to JSON
                if request.format == "markdown":
                    return {
                        "status": "error", 
                        "error": f"Markdown conversion failed: {str(e)}",
                        "fallback_data": analysis_data
                    }
                # For "both" requests, continue with just JSON but add error info
                response_data["markdown_error"] = f"Markdown conversion failed: {str(e)}"
        else:
            logger.info(f"🚫 NOT generating markdown because format is '{request.format}', not in ['markdown', 'both']")
        
        logger.info(f"DEBUG: Final response keys: {list(response_data.keys())}")
        return response_data
        
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error analyzing Instagram post: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=f"Failed to analyze Instagram post: {str(e)}"
        )