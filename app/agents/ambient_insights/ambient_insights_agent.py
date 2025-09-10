"""
Ambient Insights Agent

Generates strategic insights by analyzing user data from multiple sources including notes, conversations, and persona information.
"""

import logging
from typing import List, Optional, Dict, Any
import json
import copy

from agno.agent import Agent
from agno.models.google import Gemini
from app.utility.util_functions import load_prompt
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.models.ambient_insights_models import AmbientInsight as ImportedAmbientInsight, AmbientInsightRequest, AmbientInsightsResponse
from app.utility.json_to_markdown import user_context_to_markdown

# Convex Toolkit functions
from app.convex_toolkit.api.smart_note_convex import get_notes_by_user
from app.convex_toolkit.api.persona_convex import get_persona_convex
from app.convex_toolkit.api.chat_convex import get_user_conversations
from app.convex_toolkit.api.users import save_insights, get_ambient_data_bundle

logger = logging.getLogger(__name__)


def load_prompts() -> Dict[str, str]:
    """Load the required prompts for the ambient insights agent."""
    required_prompts = ['description', 'instructions']
    path = "ambient_insights"
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"{path}/{prompt_name}")
            logger.info(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            logger.error(f"Required prompt file '{prompt_name}' not found in /app/prompts/{path}/")
            raise
    return prompts


def create_agent(prompts: Dict[str, str], context: Dict[str, Any]) -> Agent:
    client = get_gemini_flash_client()
    model = Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    )
    return Agent(
        name="Ambient Insights Agent",
        model=model,
        instructions=prompts['instructions'],
        description=prompts['description'],
        context=context,
        response_model=AmbientInsightsResponse,
        parse_response=True,
        debug_mode=True
    )


async def _get_user_data(user_id: str) -> Dict[str, Any]:
    """
    Fetch all user context for Ambient Insights agent in one call using the ambient-data-bundle endpoint.
    """
    try:
        result = await get_ambient_data_bundle(user_id)
        if result.get("success") and "data" in result:
            user_data = result["data"]
            user_data["user_id"] = user_id
            user_data["sources_used"] = list(user_data.keys())
            return user_data
        else:
            raise Exception(result.get("error", "Failed to get user data bundle"))
    except Exception as e:
        logger.error(f"Error fetching ambient data bundle for user {user_id}: {str(e)}")
        return {"user_id": user_id, "sources_used": [], "error": str(e)}


async def generate_insights(request: AmbientInsightRequest) -> AmbientInsightsResponse:
    try:
        user_data = await _get_user_data(request.user_id)

        user_data_json = json.dumps(user_data, default=str)

        prompts = load_prompts()
        context = {"user_id": request.user_id, "user_data": user_data}

        agent = create_agent(prompts, context)

        user_message = (
            f"=== BEGIN USER DATA JSON ===\n{user_data_json}\n=== END USER DATA JSON ===\n\n"
            "Based on the user data above, generate 6-10 personalized, actionable, and specific insights that are deeply tied to the user's unique context. "
            "Avoid generic advice and reference specific details from the data."
        )

        response = agent.run(user_message)

        if hasattr(response, 'text'):
            response_text = response.text
        elif hasattr(response, 'get_content_as_string'):
            response_text = response.get_content_as_string()
        else:
            response_text = str(response)

        response = AmbientInsightsResponse.parse_raw(response_text)
        
        # Save the insights to Convex
        if response.insights:
            try:
                logger.debug(f"Preparing to save {len(response.insights)} insights for user {request.user_id}")
                insights_data = [{
                    "title": insight.title,
                    "content": insight.content,
                    "category": getattr(insight, 'category', 'auto_generated'),
                    "recommendation": getattr(insight, 'recommendation', '')
                } for insight in response.insights]
                
                logger.debug(f"Calling save_insights with data: {json.dumps(insights_data, indent=2)}")
                
                save_result = await save_insights(
                    user_id=request.user_id,
                    insights=insights_data
                )
                
                logger.info(f"Successfully saved {len(insights_data)} insights for user {request.user_id}")
                logger.debug(f"Save result: {json.dumps(save_result, indent=2) if save_result else 'No result'}")
                
            except Exception as save_error:
                logger.error(f"Error saving insights to Convex: {str(save_error)}", exc_info=True)
                # Don't fail the request if saving fails, just log the error

        return response

    except Exception as e:
        logger.error(f"Error generating ambient insights: {str(e)}")
        return AmbientInsightsResponse(
            status="error",
            insights=None,
            error=str(e)
        )


def _parse_insights(raw_text: str, max_insights: int = 10) -> List[ImportedAmbientInsight]:
    insights = []
    raw_insights = raw_text.split("\n\n")
    for raw_insight in raw_insights:
        if not raw_insight.strip():
            continue
        lines = raw_insight.strip().split("\n")
        if len(lines) >= 2:
            title = lines[0].strip().replace("**", "").replace("*", "").replace("#", "").strip()
            content = lines[1].strip()
            insights.append(ImportedAmbientInsight(title=title, content=content))
            if len(insights) >= max_insights:
                break
    return insights


async def generate_insights_with_team(request: AmbientInsightRequest) -> AmbientInsightsResponse:
    """
    Generate insights using the multi-agent team approach.
    
    This function provides enhanced insight generation by coordinating specialized agents
    (Connection, Reminder, Trend, Gap) through Agno's Team functionality. It maintains
    full backward compatibility with the existing system while offering superior
    multi-agent capabilities.
    
    Args:
        request (AmbientInsightRequest): Request containing user_id and max_insights
        
    Returns:
        AmbientInsightsResponse: Generated insights from the specialized agent team
        
    Raises:
        Falls back gracefully to the existing single-agent approach if team fails
    """
    try:
        # Import here to avoid circular imports and ensure the team is available
        from app.agents.ambient_insights.insight_team import insight_team
        
        # Get user data using the same method as the original function
        user_data = await _get_user_data(request.user_id)
        
        # Use the team to generate insights
        logger.info(f"Generating insights using multi-agent team for user {request.user_id}")
        team_response = await insight_team.generate_insights(user_data, request.user_id)
        
        # Save the insights to Convex (same pattern as original function)
        if team_response.insights:
            try:
                logger.debug(f"Preparing to save {len(team_response.insights)} team-generated insights for user {request.user_id}")
                insights_data = [{
                    "title": insight.title,
                    "content": insight.content,
                    "category": getattr(insight, 'category', 'team_generated'),
                    "recommendation": getattr(insight, 'recommendation', '')
                } for insight in team_response.insights]
                
                logger.debug(f"Calling save_insights with team data: {json.dumps(insights_data, indent=2)}")
                
                save_result = await save_insights(
                    user_id=request.user_id,
                    insights=insights_data
                )
                
                logger.info(f"Successfully saved {len(insights_data)} team-generated insights for user {request.user_id}")
                logger.debug(f"Save result: {json.dumps(save_result, indent=2) if save_result else 'No result'}")
                
            except Exception as save_error:
                logger.error(f"Error saving team insights to Convex: {str(save_error)}", exc_info=True)
                # Don't fail the request if saving fails, just log the error
        
        # Add metadata to indicate team-generated insights
        if team_response.status == "success":
            team_response.status = "team_success"
        
        return team_response
        
    except Exception as e:
        logger.error(f"Error in team-based insight generation: {str(e)}")
        logger.info(f"Falling back to single-agent approach for user {request.user_id}")
        
        # Graceful fallback to the existing single-agent approach
        try:
            fallback_response = await generate_insights(request)
            # Add metadata to indicate fallback was used
            if fallback_response.status == "success":
                fallback_response.status = "fallback_success"
            return fallback_response
        except Exception as fallback_error:
            logger.error(f"Fallback also failed: {str(fallback_error)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error=f"Both team and fallback approaches failed: {str(e)}, {str(fallback_error)}"
            )
