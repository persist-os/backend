from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.instagram.runner import run_agent, analyze_post, user_analytics
from app.convex_toolkit.api.insta_convex import get_instagram_tokens

router = APIRouter(
    prefix="/instagram",
    tags=["Instagram"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

class AnalyticsRequest(BaseModel):
    """Request model for Instagram analytics"""
    user_id: str = Field(..., description="The user ID for authentication")

@router.post("/analytics")
async def get_instagram_analytics(request: AnalyticsRequest = Body(...)):
    """
    Fetches and analyzes Instagram data for the specified user.
    The function retrieves access token from Convex, fetches Instagram data, then runs analysis.
    
    Args:
        request: Contains user ID for authentication
        
    Returns:
        Analysis results from Instagram agent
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
        
        # Extract a concise summary from the analysis
        summary = None
        if isinstance(analysis.get('analysis'), dict):
            analysis_data = analysis['analysis']
            
            # Try to get the most relevant insights
            if "content" in analysis_data:
                content = analysis_data["content"]
                if isinstance(content, str):
                    # Take the first 2-3 sentences that contain key insights
                    sentences = content.split('.')
                    key_sentences = []
                    for sentence in sentences:
                        if any(keyword in sentence.lower() for keyword in ['engagement', 'followers', 'growth', 'content', 'performance', 'trend']):
                            key_sentences.append(sentence.strip())
                            if len(key_sentences) >= 2:
                                break
                    if key_sentences:
                        summary = '. '.join(key_sentences) + '.'
                elif isinstance(content, dict):
                    # Try to extract key metrics and insights
                    insights = []
                    if "engagement_rate" in content:
                        insights.append(f"Engagement rate: {content['engagement_rate']}")
                    if "top_performing_content" in content:
                        insights.append(f"Top content: {content['top_performing_content']}")
                    if "growth_trend" in content:
                        insights.append(f"Growth trend: {content['growth_trend']}")
                    if insights:
                        summary = ' | '.join(insights)
            
            # If we still don't have a summary, try to extract from other fields
            if not summary:
                for key in ['summary', 'insights', 'recommendations']:
                    if key in analysis_data:
                        value = analysis_data[key]
                        if isinstance(value, str):
                            summary = value.split('.')[0]  # Take first sentence
                            break
                        elif isinstance(value, list) and value:
                            summary = value[0]  # Take first item
                            break

        # If we still don't have a summary, use the full analysis content
        if not summary:
            if isinstance(analysis.get('analysis'), dict):
                analysis_data = analysis['analysis']
                if "content" in analysis_data:
                    content = analysis_data["content"]
                    if isinstance(content, str):
                        summary = content
                    elif isinstance(content, dict):
                        summary = str(content)
                else:
                    summary = str(analysis_data)
            else:
                summary = str(analysis.get('analysis', {}))

        return {
            "status": "success",
            "user_id": request.user_id,
            "analysis": {
                "summary": summary,
                "full_analysis": analysis.get('analysis', {})
            }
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