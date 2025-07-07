"""
Instagram Batch Analysis Utilities

This module contains utility functions for Instagram batch analysis including
agent creation and response parsing.
"""

import json
from typing import Dict, Any, List
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility import load_prompt
from app.models.instagram_models import BatchAnalysisResponse, InsightCardData, RelatedItem

# Initialize Gemini client
client = get_gemini_flash_client()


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
            id="gemini-2.5-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=prompts,
        instructions=prompts,
        response_model=BatchAnalysisResponse,
        parse_response=True,
        debug_mode=True
    )
    
    return agent


def create_fallback_insight(analyses_count: int) -> InsightCardData:
    """
    Create a fallback insight when parsing fails.
    
    Args:
        analyses_count: Number of analyses that were processed
        
    Returns:
        InsightCardData: A fallback insight
    """
    return InsightCardData(
        platform="instagram",
        title="Content Analysis Complete",
        impact="Impact: medium",
        highlightColor="bg-heycontent-light-yellow",
        whyNow=["Analysis of your Instagram content has been completed"],
        actionSteps=["Review the individual post analyses for specific recommendations"],
        expectedOutcome="Better understanding of your content performance",
        outcomeColor="bg-heycontent-light-green",
        sourceDetails=["Based on analysis of your Instagram posts"],
        relatedItems=[RelatedItem(label="Posts Analyzed", value=str(analyses_count))]
    )


def parse_insight_data(insight_data: Dict[str, Any]) -> InsightCardData:
    """
    Parse a single insight data dictionary into an InsightCardData object.
    
    Args:
        insight_data: Dictionary containing insight data
        
    Returns:
        InsightCardData: Parsed insight data
    """
    # Ensure all required fields are present
    insight_data.setdefault('platform', 'instagram')
    insight_data.setdefault('highlightColor', 'bg-heycontent-light-yellow')
    insight_data.setdefault('outcomeColor', 'bg-heycontent-light-green')
    insight_data.setdefault('relatedItems', [])
    insight_data.setdefault('whyNow', [])
    insight_data.setdefault('actionSteps', [])
    insight_data.setdefault('sourceDetails', [])
    insight_data.setdefault('expectedOutcome', 'Improved content performance and engagement')
    
    # Convert relatedItems to RelatedItem objects
    related_items = []
    for item in insight_data.get('relatedItems', []):
        if isinstance(item, dict):
            related_items.append(RelatedItem(
                label=item.get('label', ''),
                value=item.get('value', '')
            ))
    
    return InsightCardData(
        platform=insight_data.get('platform', 'instagram'),
        title=insight_data.get('title', 'Content Insight'),
        impact=insight_data.get('impact', 'Impact: medium'),
        highlightColor=insight_data.get('highlightColor', 'bg-heycontent-light-yellow'),
        whyNow=insight_data.get('whyNow', []),
        actionSteps=insight_data.get('actionSteps', []),
        expectedOutcome=insight_data.get('expectedOutcome', 'Improved content performance and engagement'),
        outcomeColor=insight_data.get('outcomeColor', 'bg-heycontent-light-green'),
        sourceDetails=insight_data.get('sourceDetails', []),
        relatedItems=related_items
    )


def parse_string_response(agent_result: str, analyses_count: int) -> BatchAnalysisResponse:
    """
    Parse a string response from the agent.
    
    Args:
        agent_result: String response from the agent
        analyses_count: Number of analyses that were processed
        
    Returns:
        BatchAnalysisResponse: Parsed response or fallback
    """
    try:
        # Try to parse as JSON first
        parsed_data = json.loads(agent_result)
        if isinstance(parsed_data, dict) and 'insights' in parsed_data:
            # Convert the parsed data to BatchAnalysisResponse
            insights_list = []
            for insight_data in parsed_data['insights']:
                if isinstance(insight_data, dict):
                    insights_list.append(parse_insight_data(insight_data))
            
            return BatchAnalysisResponse(insights=insights_list)
        else:
            # Create a fallback response with a generic insight
            return BatchAnalysisResponse(insights=[create_fallback_insight(analyses_count)])
    except (json.JSONDecodeError, KeyError, TypeError):
        # If JSON parsing fails, create a fallback response
        return BatchAnalysisResponse(insights=[create_fallback_insight(analyses_count)])


def parse_dict_response(agent_result: Dict[str, Any], analyses_count: int) -> BatchAnalysisResponse:
    """
    Parse a dictionary response from the agent.
    
    Args:
        agent_result: Dictionary response from the agent
        analyses_count: Number of analyses that were processed
        
    Returns:
        BatchAnalysisResponse: Parsed response or fallback
    """
    try:
        if 'insights' in agent_result:
            insights_list = []
            for insight_data in agent_result['insights']:
                if isinstance(insight_data, dict):
                    insights_list.append(parse_insight_data(insight_data))
            
            return BatchAnalysisResponse(insights=insights_list)
    except Exception:
        pass
    
    # Fallback if parsing fails
    return BatchAnalysisResponse(insights=[create_fallback_insight(analyses_count)])


def parse_agent_response(agent_result: Any, analyses_count: int) -> BatchAnalysisResponse:
    """
    Parse the agent response and return a BatchAnalysisResponse.
    
    Args:
        agent_result: Raw result from the agent
        analyses_count: Number of analyses that were processed
        
    Returns:
        BatchAnalysisResponse: Parsed response or fallback
    """
    # If it's already a BatchAnalysisResponse object, return it
    if isinstance(agent_result, BatchAnalysisResponse):
        return agent_result
    
    # If it's a string, try to parse it as JSON
    if isinstance(agent_result, str):
        return parse_string_response(agent_result, analyses_count)
    
    # If it's a dict, try to convert it
    if isinstance(agent_result, dict):
        return parse_dict_response(agent_result, analyses_count)
    
    # Final fallback
    return BatchAnalysisResponse(insights=[create_fallback_insight(analyses_count)]) 