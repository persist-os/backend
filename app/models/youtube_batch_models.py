"""
Pydantic models for YouTube Batch Analysis endpoints.
"""
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List

class BatchAnalysisRequest(BaseModel):
    """Request model for batch YouTube analysis."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    channel_id: str = Field(..., description="The YouTube channel ID to analyze.")
    max_videos: Optional[int] = Field(10, description="Maximum number of videos to analyze. Defaults to 10 (enforced quota limit).")
    include_captions: Optional[bool] = Field(False, description="Whether to include video captions in the analysis.")
    include_comments: Optional[bool] = Field(False, description="Whether to include video comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all video analyses, even if they exist.")
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "channel_id": "channel123",
                    "max_videos": 10,
                    "include_captions": True,
                    "include_comments": True,
                    "force_refresh": False
                }
            ]
        }
    }

class CachedAnalysesRequest(BaseModel):
    """Request model for fetching cached analyses."""
    user_id: str = Field(..., description="The ID of the user requesting the cached analyses.")
    max_videos: Optional[int] = Field(10, description="Maximum number of videos to return. Defaults to 10 (enforced quota limit).")
    include_raw: Optional[bool] = Field(False, description="Whether to include raw analysis data. Defaults to False.")
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "max_videos": 10,
                    "include_raw": False
                }
            ]
        }
    }

class BatchAnalysisTaskPayload(BaseModel):
    """Payload model for background batch analysis task."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    task_id: str = Field(..., description="Unique task identifier.")
    analysis_params: Dict[str, Any] = Field(..., description="Parameters for the batch analysis.")
    enqueued_at: str = Field(..., description="When the task was enqueued.")

class BatchAnalysisStatusResponse(BaseModel):
    """Response model for batch analysis status."""
    status: str = Field(..., description="Current status of the analysis.")
    task_id: Optional[str] = Field(None, description="Task ID if available.")
    progress: Optional[float] = Field(None, description="Progress percentage (0-100).")
    started_at: Optional[str] = Field(None, description="When analysis started.")
    completed_at: Optional[str] = Field(None, description="When analysis completed.")
    error: Optional[str] = Field(None, description="Error message if failed.")
    data: Optional[Dict[str, Any]] = Field(None, description="Analysis results if completed.") 