"""
Universal batch analysis models for consistent data structures across all platforms.

This module defines the standard data structures used for batch analysis
across YouTube, Instagram, and Gmail platforms.
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from datetime import datetime


class InsightCard(BaseModel):
    """Standard insight card format for all platforms."""
    platform: str = Field(..., description="Platform: youtube, instagram, or gmail")
    title: str = Field(..., description="Main insight title")
    impact: str = Field(..., description="Impact level description")
    whyNow: List[str] = Field(..., description="Reasons why this insight matters now")
    actionSteps: List[str] = Field(..., description="Specific actions to take")
    expectedOutcome: str = Field(..., description="Expected result of taking action")
    sourceDetails: List[str] = Field(..., description="Details about data sources")
    relatedItems: List[Dict[str, str]] = Field(default_factory=list, description="Related metrics/data")
    highlightColor: Optional[str] = Field(None, description="UI highlight color")
    outcomeColor: Optional[str] = Field(None, description="UI outcome color")


class BatchAnalysisOptimizations(BaseModel):
    """Platform-specific optimization details."""
    cachedPostsUsed: Optional[int] = Field(None, description="Number of cached posts used")
    apiCallsSaved: Optional[int] = Field(None, description="Number of API calls saved")
    rateLimited: Optional[bool] = Field(None, description="Whether rate limiting occurred")
    fallbackToCache: Optional[bool] = Field(None, description="Whether fallback to cache was used")


class BatchAnalysisMetadata(BaseModel):
    """Analysis metadata for tracking and optimization."""
    platform: str = Field(..., description="Platform: youtube, instagram, or gmail")
    analysisType: str = Field(default="batch", description="Type of analysis")
    analyzedCount: int = Field(..., description="Actual number of items analyzed")
    requestedCount: int = Field(..., description="Number of items requested by user")
    totalAvailable: int = Field(..., description="Total items available in database")
    optimizations: Optional[BatchAnalysisOptimizations] = Field(None, description="Optimization details")
    generatedAt: str = Field(..., description="ISO timestamp when analysis was generated")


class BatchAnalysisStatus(BaseModel):
    """Status tracking for async batch analysis tasks."""
    status: str = Field(..., description="Current status: enqueued, processing, completed, failed")
    taskId: str = Field(..., description="Unique task identifier")
    progress: int = Field(default=0, description="Progress percentage 0-100")
    startedAt: Optional[str] = Field(None, description="ISO timestamp when task started")
    completedAt: Optional[str] = Field(None, description="ISO timestamp when task completed")
    error: Optional[str] = Field(None, description="Error message if failed")


class BatchAnalysisData(BaseModel):
    """Universal batch analysis response format."""
    insights: List[InsightCard] = Field(..., description="Array of insight cards")
    metadata: BatchAnalysisMetadata = Field(..., description="Analysis metadata")
    status: BatchAnalysisStatus = Field(..., description="Task status information")


def create_batch_analysis_response(
    platform: str,
    insights_array: List[Dict[str, Any]],
    analyzed_count: int,
    requested_count: int,
    total_available: int,
    task_id: str,
    optimizations: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a standardized batch analysis response.
    
    Args:
        platform: Platform name (youtube, instagram, gmail)
        insights_array: List of insight dictionaries
        analyzed_count: Actual number of items analyzed
        requested_count: Number of items requested
        total_available: Total items available in database
        task_id: Unique task identifier
        optimizations: Optional optimization details
        
    Returns:
        Standardized batch analysis response dictionary
    """
    now = datetime.utcnow().isoformat()
    
    # Convert insights to proper format if needed
    formatted_insights = []
    for insight in insights_array:
        if isinstance(insight, dict):
            # Ensure platform is set
            if 'platform' not in insight:
                insight['platform'] = platform
            formatted_insights.append(insight)
        else:
            # Handle InsightCard objects
            insight_dict = insight.dict() if hasattr(insight, 'dict') else insight
            if 'platform' not in insight_dict:
                insight_dict['platform'] = platform
            formatted_insights.append(insight_dict)
    
    response_data = {
        "insights": formatted_insights,
        "metadata": {
            "platform": platform,
            "analysisType": "batch",
            "analyzedCount": analyzed_count,
            "requestedCount": requested_count,
            "totalAvailable": total_available,
            "optimizations": optimizations or {},
            "generatedAt": now
        },
        "status": {
            "status": "completed",
            "taskId": task_id,
            "progress": 100,
            "completedAt": now
        }
    }
    
    return response_data


def create_batch_analysis_status_response(
    platform: str,
    task_id: str,
    status: str = "enqueued",
    progress: int = 0,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    error: Optional[str] = None,
    insights_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a standardized batch analysis status response.
    
    Args:
        platform: Platform name
        task_id: Unique task identifier
        status: Current status
        progress: Progress percentage
        started_at: When task started
        completed_at: When task completed
        error: Error message if failed
        insights_data: Complete insights data if completed
        
    Returns:
        Standardized status response
    """
    status_response = {
        "status": {
            "status": status,
            "taskId": task_id,
            "progress": progress
        }
    }
    
    if started_at:
        status_response["status"]["startedAt"] = started_at
    if completed_at:
        status_response["status"]["completedAt"] = completed_at
    if error:
        status_response["status"]["error"] = error
    
    # If completed and we have insights data, include the full response
    if status == "completed" and insights_data:
        status_response.update(insights_data)
    
    return status_response 