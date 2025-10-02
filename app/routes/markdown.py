"""
Markdown conversion API routes.

Provides endpoints for converting JSON data to markdown format for use in both 
AI prompt construction and UI display.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional, List, Union
from pydantic import BaseModel, Field
from app.utility.json_to_markdown import (
    json_to_markdown,
    youtube_to_markdown,
    insights_to_markdown,
    user_context_to_markdown,
    MarkdownConverter
)

router = APIRouter(prefix="/markdown", tags=["markdown"])

class MarkdownConversionRequest(BaseModel):
    """Request model for markdown conversion."""
    data: Union[Dict[str, Any], List[Any]]
    title: Optional[str] = None
    exclude_fields: Optional[List[str]] = None
    max_list_items: Optional[int] = 10
    max_text_length: Optional[int] = 500
    include_timestamps: Optional[bool] = True
    compact_mode: Optional[bool] = False

class MarkdownConversionResponse(BaseModel):
    """Response model for markdown conversion."""
    markdown: str
    success: bool = True
    error: Optional[str] = None

class YouTubeMarkdownRequest(BaseModel):
    """Request model for YouTube-specific markdown conversion."""
    data: Dict[str, Any]
    title: Optional[str] = "YouTube Video"

class InsightsMarkdownRequest(BaseModel):
    """Request model for insights/analysis markdown conversion."""
    data: Dict[str, Any]
    title: Optional[str] = "Content Analysis"

class UserContextMarkdownRequest(BaseModel):
    """Request model for user context markdown conversion."""
    data: Dict[str, Any]
    persona_info: Optional[Dict[str, Any]] = None
    include_social_accounts: Optional[bool] = True

@router.post("/convert", response_model=MarkdownConversionResponse)
async def convert_json_to_markdown(request: MarkdownConversionRequest):
    """
    Convert arbitrary JSON data to markdown format.
    
    This endpoint provides flexible conversion of any JSON structure to readable markdown.
    Useful for displaying structured data in both UI components and AI prompts.
    """
    try:
        # Build converter configuration
        converter_kwargs = {}
        if request.exclude_fields:
            converter_kwargs['exclude_fields'] = set(request.exclude_fields)
        if request.max_list_items is not None:
            converter_kwargs['max_list_items'] = request.max_list_items
        if request.max_text_length is not None:
            converter_kwargs['max_text_length'] = request.max_text_length
        if request.include_timestamps is not None:
            converter_kwargs['include_timestamps'] = request.include_timestamps
        if request.compact_mode is not None:
            converter_kwargs['compact_mode'] = request.compact_mode
        
        # Convert to markdown
        markdown_result = json_to_markdown(
            data=request.data,
            title=request.title,
            **converter_kwargs
        )
        
        return MarkdownConversionResponse(markdown=markdown_result)
        
    except Exception as e:
        return MarkdownConversionResponse(
            markdown="",
            success=False,
            error=f"Conversion failed: {str(e)}"
        )

@router.post("/youtube", response_model=MarkdownConversionResponse)
async def convert_youtube_to_markdown(request: YouTubeMarkdownRequest):
    """
    Convert YouTube metadata to optimized markdown format.
    
    This endpoint is specifically designed for YouTube video data including views,
    likes, comments, channel information, and other video metadata.
    """
    try:
        markdown_result = youtube_to_markdown(request.data)
        
        if request.title and request.title != "YouTube Video":
            markdown_result = f"# {request.title}\n\n{markdown_result}"
        
        return MarkdownConversionResponse(markdown=markdown_result)
        
    except Exception as e:
        return MarkdownConversionResponse(
            markdown="",
            success=False,
            error=f"YouTube conversion failed: {str(e)}"
        )

@router.post("/insights", response_model=MarkdownConversionResponse)
async def convert_insights_to_markdown(request: InsightsMarkdownRequest):
    """
    Convert analysis/insights data to markdown format.
    
    This endpoint is optimized for displaying AI analysis results, performance scores,
    content insights, and other analytical data in a human-readable format.
    """
    try:
        markdown_result = insights_to_markdown(request.data)
        
        if request.title and request.title != "Content Analysis":
            # Replace the default title with the custom one
            lines = markdown_result.split('\n')
            if lines and lines[0].startswith('# '):
                lines[0] = f"# {request.title}"
                markdown_result = '\n'.join(lines)
        
        return MarkdownConversionResponse(markdown=markdown_result)
        
    except Exception as e:
        return MarkdownConversionResponse(
            markdown="",
            success=False,
            error=f"Insights conversion failed: {str(e)}"
        )

@router.post("/user-context", response_model=MarkdownConversionResponse)
async def convert_user_context_to_markdown(request: UserContextMarkdownRequest):
    """
    Convert user/creator context to markdown for prompt injection.
    
    This endpoint is designed for preparing user context data for AI prompts,
    including user profile information, social accounts, and optional persona data.
    """
    try:
        # Merge persona information if provided (TODO: Replace with crystal data)
        context_data = request.data.copy()
        if request.persona_info:
            context_data['persona'] = request.persona_info  # ⚠️ DEPRECATED: Use crystal data instead
        
        # Configure for prompt-friendly output
        markdown_result = user_context_to_markdown(
            context_data,
            exclude_fields={'apiKey', 'password', 'secret', 'token', '_id', 'creationTime'}
        )
        
        return MarkdownConversionResponse(markdown=markdown_result)
        
    except Exception as e:
        return MarkdownConversionResponse(
            markdown="",
            success=False,
            error=f"User context conversion failed: {str(e)}"
        )

@router.get("/example")
async def get_markdown_examples():
    """
    Get example markdown outputs for different data types.
    
    This endpoint provides sample conversions to help understand the formatting
    capabilities of the markdown conversion utility.
    """
    examples = {
        "youtube_example": {
            "input": {
                "title": "How Burnout Hits Creators",
                "viewCount": 183000,
                "likeCount": 5200,
                "commentCount": 340,
                "channelTitle": "Creator Academy",
                "publishedAt": "2024-01-15T10:30:00Z"
            },
            "output": youtube_to_markdown({
                "title": "How Burnout Hits Creators",
                "viewCount": 183000,
                "likeCount": 5200,
                "commentCount": 340,
                "channelTitle": "Creator Academy",
                "publishedAt": "2024-01-15T10:30:00Z"
            })
        },
        "insights_example": {
            "input": {
                "performanceScore": 8,
                "contentType": "Educational",
                "mainTopics": ["Creator Burnout", "Mental Health", "Work-Life Balance"],
                "audienceReaction": {
                    "overallSentiment": 7,
                    "keyTakeaways": ["Take breaks", "Set boundaries"]
                }
            },
            "output": insights_to_markdown({
                "performanceScore": 8,
                "contentType": "Educational",
                "mainTopics": ["Creator Burnout", "Mental Health", "Work-Life Balance"],
                "audienceReaction": {
                    "overallSentiment": 7,
                    "keyTakeaways": ["Take breaks", "Set boundaries"]
                }
            })
        },
        "user_context_example": {
            "input": {
                "name": "John Creator",
                "email": "john@example.com",
                "isActive": True,
                "socialAccounts": [
                    {
                        "platform": "youtube",
                        "username": "johncreator",
                        "followers": 50000
                    }
                ]
            },
            "output": user_context_to_markdown({
                "name": "John Creator",
                "email": "john@example.com",
                "isActive": True,
                "socialAccounts": [
                    {
                        "platform": "youtube",
                        "username": "johncreator",
                        "followers": 50000
                    }
                ]
            })
        }
    }
    
    return examples 