"""
Instagram Batch Analysis Commands

This module contains the core functionality for analyzing multiple Instagram post analyses
and generating insights about content performance, trends, and optimization opportunities.
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility import load_prompt

# Initialize Gemini client
client = get_gemini_flash_client()

class RelatedItem(BaseModel):
    """A single related item with label and value."""
    label: str = Field(..., description="The label for this item")
    value: str = Field(..., description="The value for this item")

class InsightCardData(BaseModel):
    """Data structure for insight cards in the UI."""
    platform: str = Field(default="instagram", description="The platform this insight is for")
    title: str = Field(..., description="The main title of the insight")
    impact: str = Field(..., description="The impact level of the insight (e.g., 'Impact: high')")
    highlightColor: str = Field(default="bg-heycontent-light-yellow", description="Background color for the insight card")
    whyNow: List[str] = Field(..., description="List of reasons why this insight is relevant now")
    actionSteps: List[str] = Field(..., description="List of actionable steps to implement the insight")
    expectedOutcome: str = Field(..., description="The expected outcome of implementing the action steps")
    outcomeColor: str = Field(default="bg-heycontent-light-green", description="Background color for the outcome section")
    sourceDetails: List[str] = Field(..., description="List of details about the source of the insight")
    relatedItems: List[RelatedItem] = Field(default=[], description="List of related items with labels and values")

class BatchAnalysisResponse(BaseModel):
    """Response model for batch analysis containing insights in card format."""
    insights: List[InsightCardData] = Field(..., description="List of insights formatted for the UI cards")

def create_batch_analysis_agent() -> Agent:
    """
    Create and configure the batch analysis agent.
    
    Returns:
        Agent: Configured agent for batch Instagram post analysis
    """
    # Load prompts
    prompts = load_prompt("batch_instagram_analysis/instructions")
    
    # Create the agent
    agent = Agent(
        name="Instagram Batch Analysis Agent",
        model=Gemini(
            id="gemini-2.0-flash-exp",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description="You are an expert Instagram content analyst specializing in identifying patterns, trends, and optimization opportunities across multiple post analyses. Your goal is to provide actionable insights that help content creators improve their Instagram content strategy.",
        instructions=prompts,
        response_model=BatchAnalysisResponse,
        parse_response=True,
        debug_mode=True
    )
    
    return agent

def analyze_post_batch(analyses: List[Dict[str, Any]]) -> BatchAnalysisResponse:
    """
    Analyze multiple Instagram post analyses to generate insights.
    
    Args:
        analyses: List of Instagram post analysis results
        
    Returns:
        BatchAnalysisResponse containing insights formatted for UI cards
    """
    agent = create_batch_analysis_agent()
    
    # Run the agent with the analyses
    result = agent.run(
        message=f"Analyze these Instagram post analyses and provide insights in the format of actionable cards: {analyses}",
        stream=False
    )
    
    return result.content if hasattr(result, 'content') else result

def format_insights_for_display(insights: BatchAnalysisResponse) -> Dict[str, List[Dict[str, Any]]]:
    """
    Format insights for display in a user-friendly format.
    
    Args:
        insights: BatchAnalysisResponse containing the insights
        
    Returns:
        Dict containing formatted insights ready for UI display
    """
    return {
        "insights": [
            {
                "platform": insight.platform,
                "title": insight.title,
                "impact": insight.impact,
                "highlightColor": insight.highlightColor,
                "whyNow": insight.whyNow,
                "actionSteps": insight.actionSteps,
                "expectedOutcome": insight.expectedOutcome,
                "outcomeColor": insight.outcomeColor,
                "sourceDetails": insight.sourceDetails,
                "relatedItems": [{"label": item.label, "value": item.value} for item in insight.relatedItems]
            }
            for insight in insights.insights
        ]
    } 