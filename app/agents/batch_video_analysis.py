"""
Batch Video Analysis Agent

This agent performs advanced analysis on multiple video analyses to generate insights about content performance,
trends, and optimization opportunities.
"""

from typing import Dict, Any, List
from pydantic import BaseModel, Field
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility import load_prompt
from app.agents.youtube.batch_analysis import analyze_video_batch, format_insights_for_display, BatchAnalysisResponse

# Initialize Gemini client
client = get_gemini_flash_client()

class VideoInsight(BaseModel):
    insight: str = Field(..., description="The key insight discovered from the analysis")
    explanation: str = Field(..., description="Detailed explanation of why this insight is important and how it can be applied")

class BatchAnalysisResponse(BaseModel):
    topic_performance: List[VideoInsight] = Field(..., description="Insights about how different topics perform")
    content_optimization: List[VideoInsight] = Field(..., description="Insights about content optimization opportunities")
    engagement_patterns: List[VideoInsight] = Field(..., description="Insights about engagement patterns and what drives success")
    growth_opportunities: List[VideoInsight] = Field(..., description="Insights about potential growth opportunities")
    best_practices: List[VideoInsight] = Field(..., description="Insights about best practices derived from successful videos")

def create_batch_analysis_agent():
    """Create the batch video analysis agent with its prompts."""
    # Load prompts
    prompts = load_prompt("batch_video_analysis/instructions")
    
    # Create the agent
    agent = Agent(
        name="Batch Video Analysis Agent",
        model=Gemini(
            id="gemini-2.0-flash-exp",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description="You are an expert video content analyst specializing in identifying patterns, trends, and optimization opportunities across multiple video analyses. Your goal is to provide actionable insights that help content creators improve their content strategy.",
        instructions=prompts,
        response_model=BatchAnalysisResponse,
        parse_response=True,
        debug_mode=True
    )
    
    return agent

def analyze_batch_videos(analyses: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, str]]]:
    """
    Analyze multiple video analyses to generate insights.
    
    Args:
        analyses: List of video analysis results
        
    Returns:
        Dict containing formatted insights across different categories
    """
    # Get insights from the YouTube batch analysis module
    insights = analyze_video_batch(analyses)
    
    # Format the insights for display
    return format_insights_for_display(insights) 