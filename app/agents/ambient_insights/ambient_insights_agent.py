"""
Ambient Insights Agent

Generates strategic insights by analyzing user data from multiple sources including notes, conversations, YouTube analytics, and persona information.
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
from app.convex_toolkit.api.youtube_analysis import get_youtube_analyses_by_user
from app.convex_toolkit.api.persona_convex import get_persona_convex
from app.convex_toolkit.api.chat_convex import get_user_conversations
from app.convex_toolkit.api.users import save_insights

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
    user_data = {"user_id": user_id, "sources_used": []}

    async def safe_call(coro, key, extract_key=None):
        try:
            result = await coro
            logger.debug(f"Raw fetch result for {key}: {json.dumps(result, default=str)[:1000]}")  # Log first 1000 chars
            if extract_key:
                if isinstance(result, dict) and result.get("success"):
                    data = result.get(extract_key, [])
                    # Limit to last 3 items if list
                    if isinstance(data, list):
                        data = data[-3:]
                    user_data[key] = data
                    user_data["sources_used"].append(key)
                    logger.info(f"Fetched {len(user_data[key])} items for {key}.")
                elif isinstance(result, list):
                    data = result
                    if isinstance(data, list):
                        data = data[-3:]
                    user_data[key] = data
                    user_data["sources_used"].append(key)
                    logger.info(f"Fetched {len(user_data[key])} items for {key}.")
                else:
                    user_data[key] = []
                    logger.warning(f"No data found for {key}.")
            else:
                if isinstance(result, dict) and result.get("success"):
                    # For persona, get active persona only
                    personas = result.get(key, {})
                    if isinstance(personas, list):
                        active_personas = [p for p in personas if p.get('isActive')]
                        user_data[key] = active_personas[0] if active_personas else (personas[-1] if personas else {})
                    else:
                        user_data[key] = personas
                    user_data["sources_used"].append(key)
                    logger.info(f"Fetched data for {key}.")
                else:
                    user_data[key] = {}
                    logger.warning(f"No data found for {key}.")
        except Exception as e:
            logger.error(f"Error fetching {key} for user {user_id}: {str(e)}")
            user_data[key] = [] if extract_key else {}

    await safe_call(get_user_conversations(user_id=user_id, limit=20), "conversations", "conversations")
    await safe_call(get_notes_by_user(user_id=user_id), "notes", "notes")
    await safe_call(get_youtube_analyses_by_user(user_id=user_id), "youtube_analytics", "analyses")
    await safe_call(get_persona_convex(user_id=user_id), "persona")

    logger.debug(f"Final user_data dict for user {user_id}: {json.dumps(user_data, default=str)[:2000]}")

    return user_data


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
