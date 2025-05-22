"""
Instagram Post Analysis API Endpoint

This module provides an API endpoint to analyze an Instagram post.
It accepts post data and metrics, then returns AI-generated insights.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, Any
import os

from app.agents.instagram.instagram_post import analyze_instagram_post
from app.models.instagram import MediaDataAnalysis

router = APIRouter()
security = HTTPBearer()

class PostAnalysisRequest:
    """Request model for Instagram post analysis"""
    def __init__(self, post_data: Dict[str, Any], metrics: Dict[str, Any]):
        self.post_data = post_data
        self.metrics = metrics

@router.post("/analyze", response_model=MediaDataAnalysis)
async def analyze_post(
    request: PostAnalysisRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> MediaDataAnalysis:
    """
    Analyze an Instagram post and return insights.
    
    Args:
        request: Contains post data and metrics
        credentials: Bearer token for authentication
        
    Returns:
        Analysis of the Instagram post
    """
    try:
        # Verify the API key
        api_key = credentials.credentials
        if not api_key or api_key != os.getenv("API_KEY"):
            raise HTTPException(status_code=401, detail="Invalid API key")
        
        # Analyze the post
        analysis = await analyze_instagram_post(
            post_data=request.post_data,
            metrics=request.metrics
        )
        
        return analysis
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error analyzing Instagram post: {str(e)}"
        )
