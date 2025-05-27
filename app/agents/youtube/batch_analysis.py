"""
YouTube Batch Analysis Commands

This module contains the core functionality for analyzing multiple YouTube video analyses
and generating insights about content performance, trends, and optimization opportunities.
"""

from typing import Dict, Any, List
from pydantic import BaseModel, Field
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility import load_prompt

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

def create_batch_analysis_agent() -> Agent:
    """
    Create and configure the batch analysis agent.
    
    Returns:
        Agent: Configured agent for batch video analysis
    """
    # Load prompts
    prompts = load_prompt("batch_video_analysis/instructions")
    
    # Create the agent
    agent = Agent(
        name="YouTube Batch Analysis Agent",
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

def analyze_video_batch(analyses: List[Dict[str, Any]]) -> BatchAnalysisResponse:
    """
    Analyze multiple video analyses to generate insights.
    
    Args:
        analyses: List of video analysis results
        
    Returns:
        BatchAnalysisResponse containing insights across different categories
    """
    agent = create_batch_analysis_agent()
    
    # Run the agent with the analyses
    result = agent.run(
        message=f"Analyze these video analyses and provide insights: {analyses}",
        stream=False
    )
    
    return result.content if hasattr(result, 'content') else result

def format_insights_for_display(insights: BatchAnalysisResponse) -> Dict[str, List[Dict[str, str]]]:
    """
    Format insights for display in a user-friendly format.
    
    Args:
        insights: BatchAnalysisResponse containing the insights
        
    Returns:
        Dict containing formatted insights by category
    """
    return {
        "topic_performance": [
            {"insight": i.insight, "explanation": i.explanation}
            for i in insights.topic_performance
        ],
        "content_optimization": [
            {"insight": i.insight, "explanation": i.explanation}
            for i in insights.content_optimization
        ],
        "engagement_patterns": [
            {"insight": i.insight, "explanation": i.explanation}
            for i in insights.engagement_patterns
        ],
        "growth_opportunities": [
            {"insight": i.insight, "explanation": i.explanation}
            for i in insights.growth_opportunities
        ],
        "best_practices": [
            {"insight": i.insight, "explanation": i.explanation}
            for i in insights.best_practices
        ]
    } 