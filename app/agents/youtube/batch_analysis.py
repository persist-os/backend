"""
YouTube Batch Analysis Commands

This module contains the core functionality for analyzing multiple YouTube video analyses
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
    platform: str = Field(default="youtube", description="The platform this insight is for")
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
        BatchAnalysisResponse containing insights formatted for UI cards
    """
    agent = create_batch_analysis_agent()
    
    # Run the agent with the analyses
    result = agent.run(
        message=f"Analyze these video analyses and provide insights in the format of actionable cards: {analyses}",
        stream=False
    )
    
    # Handle different return types from the agent
    if hasattr(result, 'content'):
        agent_result = result.content
    else:
        agent_result = result
    
    # Check if the result is a string (parsing failed)
    if isinstance(agent_result, str):
        # Try to parse the string as JSON or create a fallback response
        import json
        try:
            # Try to parse as JSON first
            parsed_data = json.loads(agent_result)
            if isinstance(parsed_data, dict) and 'insights' in parsed_data:
                # Convert the parsed data to BatchAnalysisResponse
                insights_list = []
                for insight_data in parsed_data['insights']:
                    if isinstance(insight_data, dict):
                        # Ensure all required fields are present
                        insight_data.setdefault('platform', 'youtube')
                        insight_data.setdefault('highlightColor', 'bg-heycontent-light-yellow')
                        insight_data.setdefault('outcomeColor', 'bg-heycontent-light-green')
                        insight_data.setdefault('relatedItems', [])
                        insight_data.setdefault('whyNow', [])
                        insight_data.setdefault('actionSteps', [])
                        insight_data.setdefault('sourceDetails', [])
                        insight_data.setdefault('expectedOutcome', 'Improved video performance and engagement')
                        
                        # Convert relatedItems to RelatedItem objects
                        related_items = []
                        for item in insight_data.get('relatedItems', []):
                            if isinstance(item, dict):
                                related_items.append(RelatedItem(
                                    label=item.get('label', ''),
                                    value=item.get('value', '')
                                ))
                        
                        insights_list.append(InsightCardData(
                            platform=insight_data.get('platform', 'youtube'),
                            title=insight_data.get('title', 'Video Insight'),
                            impact=insight_data.get('impact', 'Impact: medium'),
                            highlightColor=insight_data.get('highlightColor', 'bg-heycontent-light-yellow'),
                            whyNow=insight_data.get('whyNow', []),
                            actionSteps=insight_data.get('actionSteps', []),
                            expectedOutcome=insight_data.get('expectedOutcome', 'Improved video performance and engagement'),
                            outcomeColor=insight_data.get('outcomeColor', 'bg-heycontent-light-green'),
                            sourceDetails=insight_data.get('sourceDetails', []),
                            relatedItems=related_items
                        ))
                
                return BatchAnalysisResponse(insights=insights_list)
            else:
                # Create a fallback response with a generic insight
                fallback_insight = InsightCardData(
                    platform="youtube",
                    title="Video Analysis Complete",
                    impact="Impact: medium",
                    highlightColor="bg-heycontent-light-yellow",
                    whyNow=["Analysis of your YouTube content has been completed"],
                    actionSteps=["Review the individual video analyses for specific recommendations"],
                    expectedOutcome="Better understanding of your video performance",
                    outcomeColor="bg-heycontent-light-green",
                    sourceDetails=["Based on analysis of your YouTube videos"],
                    relatedItems=[RelatedItem(label="Videos Analyzed", value=str(len(analyses)))]
                )
                return BatchAnalysisResponse(insights=[fallback_insight])
        except (json.JSONDecodeError, KeyError, TypeError):
            # If JSON parsing fails, create a fallback response
            fallback_insight = InsightCardData(
                platform="youtube",
                title="Video Analysis Complete",
                impact="Impact: medium",
                highlightColor="bg-heycontent-light-yellow",
                whyNow=["Analysis of your YouTube content has been completed"],
                actionSteps=["Review the individual video analyses for specific recommendations"],
                expectedOutcome="Better understanding of your video performance",
                outcomeColor="bg-heycontent-light-green",
                sourceDetails=["Based on analysis of your YouTube videos"],
                relatedItems=[RelatedItem(label="Videos Analyzed", value=str(len(analyses)))]
            )
            return BatchAnalysisResponse(insights=[fallback_insight])
    
    # If it's already a BatchAnalysisResponse object, return it
    if isinstance(agent_result, BatchAnalysisResponse):
        return agent_result
    
    # If it's a dict, try to convert it
    if isinstance(agent_result, dict):
        try:
            if 'insights' in agent_result:
                insights_list = []
                for insight_data in agent_result['insights']:
                    if isinstance(insight_data, dict):
                        # Ensure all required fields are present
                        insight_data.setdefault('platform', 'youtube')
                        insight_data.setdefault('highlightColor', 'bg-heycontent-light-yellow')
                        insight_data.setdefault('outcomeColor', 'bg-heycontent-light-green')
                        insight_data.setdefault('relatedItems', [])
                        insight_data.setdefault('whyNow', [])
                        insight_data.setdefault('actionSteps', [])
                        insight_data.setdefault('sourceDetails', [])
                        insight_data.setdefault('expectedOutcome', 'Improved video performance and engagement')
                        
                        # Convert relatedItems to RelatedItem objects
                        related_items = []
                        for item in insight_data.get('relatedItems', []):
                            if isinstance(item, dict):
                                related_items.append(RelatedItem(
                                    label=item.get('label', ''),
                                    value=item.get('value', '')
                                ))
                        
                        insights_list.append(InsightCardData(
                            platform=insight_data.get('platform', 'youtube'),
                            title=insight_data.get('title', 'Video Insight'),
                            impact=insight_data.get('impact', 'Impact: medium'),
                            highlightColor=insight_data.get('highlightColor', 'bg-heycontent-light-yellow'),
                            whyNow=insight_data.get('whyNow', []),
                            actionSteps=insight_data.get('actionSteps', []),
                            expectedOutcome=insight_data.get('expectedOutcome', 'Improved video performance and engagement'),
                            outcomeColor=insight_data.get('outcomeColor', 'bg-heycontent-light-green'),
                            sourceDetails=insight_data.get('sourceDetails', []),
                            relatedItems=related_items
                        ))
                
                return BatchAnalysisResponse(insights=insights_list)
        except Exception:
            pass
    
    # Final fallback
    fallback_insight = InsightCardData(
        platform="youtube",
        title="Video Analysis Complete",
        impact="Impact: medium",
        highlightColor="bg-heycontent-light-yellow",
        whyNow=["Analysis of your YouTube content has been completed"],
        actionSteps=["Review the individual video analyses for specific recommendations"],
        expectedOutcome="Better understanding of your video performance",
        outcomeColor="bg-heycontent-light-green",
        sourceDetails=["Based on analysis of your YouTube videos"],
        relatedItems=[RelatedItem(label="Videos Analyzed", value=str(len(analyses)))]
    )
    return BatchAnalysisResponse(insights=[fallback_insight])

def format_insights_for_display(insights: BatchAnalysisResponse) -> List[Dict[str, Any]]:
    """
    Format insights for display as a direct array (frontend standard format).
    
    Args:
        insights: BatchAnalysisResponse containing the insights
        
    Returns:
        List of insights ready for UI display (direct array format)
    """
    return [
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