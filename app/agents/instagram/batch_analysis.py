"""
Instagram Batch Analysis Commands

This module contains the core functionality for analyzing multiple Instagram post analyses
and generating insights about content performance, trends, and optimization opportunities.
"""

from typing import Dict, Any, List
from app.models.instagram_models import BatchAnalysisResponse
from .utils.agent_utils import create_instagram_agent, get_agent_response_content, extract_json_from_response
from .utils.response_parser import create_fallback_insight, parse_insight_data


def analyze_post_batch(analyses: List[Dict[str, Any]]) -> BatchAnalysisResponse:
    """
    Analyze multiple Instagram post analyses to generate insights.
    
    Args:
        analyses: List of Instagram post analysis results
        
    Returns:
        BatchAnalysisResponse containing insights formatted for UI cards
    """
    # Create agent using shared utility
    agent = create_instagram_agent(
        name="Instagram Batch Analysis Agent",
        prompt_key="batch_instagram_analysis",
        response_model=BatchAnalysisResponse,
        parse_response=True,
        debug_mode=True
    )
    
    # Run the agent with the analyses
    result = agent.run(
        message=f"Analyze these Instagram post analyses and provide insights in the format of actionable cards: {analyses}",
        stream=False
    )
    
    # Get response content and parse
    agent_result = get_agent_response_content(result)
    return parse_agent_response(agent_result, len(analyses))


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
        parsed_data = extract_json_from_response(agent_result)
        if parsed_data and 'insights' in parsed_data:
            insights_list = [
                parse_insight_data(insight_data) 
                for insight_data in parsed_data['insights'] 
                if isinstance(insight_data, dict)
            ]
            return BatchAnalysisResponse(insights=insights_list)
        return BatchAnalysisResponse(insights=[create_fallback_insight(analyses_count)])
    
    # If it's a dict, try to convert it
    if isinstance(agent_result, dict) and 'insights' in agent_result:
        insights_list = [
            parse_insight_data(insight_data) 
            for insight_data in agent_result['insights'] 
            if isinstance(insight_data, dict)
        ]
        return BatchAnalysisResponse(insights=insights_list)
    
    # Final fallback
    return BatchAnalysisResponse(insights=[create_fallback_insight(analyses_count)])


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