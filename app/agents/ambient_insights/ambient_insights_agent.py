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
        dependencies=context,
        output_schema=AmbientInsightsResponse,
        parse_response=True,
        debug_mode=False
    )


async def _get_user_data(user_id: str) -> Dict[str, Any]:
    """
    Fetch all user context for Ambient Insights agent in one call using the ambient-data-bundle endpoint.
    Robust error handling ensures system never fails due to data fetch issues.
    """
    try:
        result = await get_ambient_data_bundle(user_id)
        
        # Log the raw ambient data bundle for debugging
        logger.info(f"Raw ambient data bundle result for user {user_id}: {json.dumps(result, indent=2, default=str)}")
        
        if result.get("success") and "data" in result:
            user_data = result["data"]
            user_data["user_id"] = user_id
            user_data["sources_used"] = list(user_data.keys())
            
            # Log the user data before optimization
            logger.info(f"User data before optimization for user {user_id}: {json.dumps(user_data, indent=2, default=str)}")
            
            return user_data
        else:
            logger.warning(f"Failed to get user data bundle for user {user_id}: {result.get('error', 'Unknown error')}")
            # Return minimal valid structure instead of failing
            return {
                "user_id": user_id, 
                "sources_used": [], 
                "conversations": [],
                "notes": [],
                "crystals": [],
                "crystalShards": [],
                "projects": []
            }
    except Exception as e:
        logger.error(f"Error fetching ambient data bundle for user {user_id}: {str(e)}")
        # Return minimal valid structure instead of failing
        return {
            "user_id": user_id, 
            "sources_used": [], 
            "conversations": [],
            "notes": [],
            "crystals": [],
            "crystalShards": [],
            "projects": []
        }


def _optimize_data_for_ai(user_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Optimize user data to prevent it from being too long for AI input while preserving key insights.
    """
    optimized_data = {}
    
    # Keep essential metadata
    optimized_data["user_id"] = user_data.get("user_id")
    optimized_data["sources_used"] = user_data.get("sources_used", [])
    
    # Optimize conversations - keep only key content
    conversations = user_data.get("conversations", [])
    optimized_data["conversations"] = []
    for conv in conversations[:3]:  # Limit to 3 most recent
        optimized_conv = {
            "title": conv.get("title", "")[:100],  # Truncate long titles
            "messages": []
        }
        # Keep only last few messages per conversation
        messages = conv.get("messages", [])
        for msg in messages[-3:]:  # Last 3 messages
            optimized_msg = {
                "role": msg.get("role"),
                "content": msg.get("content", "")[:200]  # Truncate long messages
            }
            optimized_conv["messages"].append(optimized_msg)
        optimized_data["conversations"].append(optimized_conv)
    
    # Optimize notes - keep only key content
    notes = user_data.get("notes", [])
    optimized_data["notes"] = []
    for note in notes[:3]:  # Limit to 3 most recent
        optimized_note = {
            "title": note.get("title", "")[:100],
            "content": note.get("content", "")[:300]  # Truncate long content
        }
        optimized_data["notes"].append(optimized_note)
    
    # Keep persona data as-is (usually small)
    if user_data.get("persona"):
        optimized_data["persona"] = user_data["persona"]
    
    # Optimize crystals - keep only essential fields
    crystals = user_data.get("crystals", [])
    optimized_data["crystals"] = []
    for crystal in crystals:
        optimized_crystal = {
            "name": crystal.get("name", "")[:50],
            "description": crystal.get("description", "")[:200],
            "dimension": crystal.get("dimension"),
            "confidence_score": crystal.get("confidence_score"),
            "tags": crystal.get("tags", [])[:5]  # Limit tags
        }
        optimized_data["crystals"].append(optimized_crystal)
    
    # Optimize crystal shards - keep only key content
    crystal_shards = user_data.get("crystalShards", [])
    optimized_data["crystalShards"] = []
    for shard in crystal_shards[:10]:  # Limit to 10 most recent
        optimized_shard = {
            "quote": shard.get("quote", "")[:150],  # Truncate long quotes
            "source": shard.get("source", "")[:100],
            "confidence_level": shard.get("confidence_level"),
            "tags": shard.get("tags", [])[:3]  # Limit tags
        }
        optimized_data["crystalShards"].append(optimized_shard)
    
    # Optimize projects - keep structured summary
    projects = user_data.get("projects", [])
    optimized_data["projects"] = []
    for project in projects[:5]:  # Limit to 5 most recent projects
        optimized_project = {
            "name": project.get("name", "")[:50],
            "description": project.get("description", "")[:200] if project.get("description") else None,
            "createdAt": project.get("createdAt"),
            "updatedAt": project.get("updatedAt"),
            "summary": project.get("summary", {})
        }
        optimized_data["projects"].append(optimized_project)
    
    return optimized_data


async def generate_insights(request: AmbientInsightRequest) -> AmbientInsightsResponse:
    """
    Generate ambient insights with robust error handling to prevent system failure.
    """
    try:
        # Get user data with fallback to empty structure
        user_data = await _get_user_data(request.user_id)
        
        # Ensure user_data is always valid
        if not isinstance(user_data, dict):
            logger.warning(f"Invalid user_data type for user {request.user_id}, using fallback")
            user_data = {
                "user_id": request.user_id, 
                "sources_used": [], 
                "conversations": [],
                "notes": [],
                "crystals": [],
                "crystalShards": [],
                "projects": []
            }

        user_data_json = json.dumps(user_data, default=str)

        # Load prompts with error handling
        try:
            prompts = load_prompts()
        except Exception as prompt_error:
            logger.error(f"Failed to load prompts: {str(prompt_error)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error="Failed to load system prompts"
            )

        context = {"user_id": request.user_id, "user_data": user_data}

        # Create agent with error handling
        try:
            agent = create_agent(prompts, context)
        except Exception as agent_error:
            logger.error(f"Failed to create agent: {str(agent_error)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error="Failed to create AI agent"
            )

        user_message = (
            f"=== BEGIN USER DATA JSON ===\n{user_data_json}\n=== END USER DATA JSON ===\n\n"
            "Based on the user data above, generate EXACTLY 10 personalized AI prompts that the user might ask themselves, "
            "written in their own voice and tone. These should be questions that move their thinking forward, not backward. "
            "Study their conversations, notes, and crystal quotes to match their exact speaking patterns and vocabulary. "
            "Never suggest revisiting topics already discussed - always suggest the NEXT step or new angle. "
            "Make each prompt concise (max 20 words) and highly intentional. Reference specific details from their data "
            "to make each prompt deeply personal and forward-moving. "
            "CRITICAL: Do NOT mention user IDs, system identifiers, or any technical references in the prompts. "
            "Focus only on meaningful content, thoughts, and personal insights from their conversations, notes, and projects."
        )

        # Run agent with error handling
        try:
            response = agent.run(user_message)
        except Exception as run_error:
            logger.error(f"Failed to run agent: {str(run_error)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error="Failed to generate insights"
            )

        # Extract response text with error handling
        try:
            if hasattr(response, 'text'):
                response_text = response.text
            elif hasattr(response, 'get_content_as_string'):
                response_text = response.get_content_as_string()
            else:
                response_text = str(response)
        except Exception as extract_error:
            logger.error(f"Failed to extract response text: {str(extract_error)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error="Failed to process AI response"
            )

        # Parse response with error handling
        try:
            parsed_response = AmbientInsightsResponse.parse_raw(response_text)
        except Exception as parse_error:
            logger.error(f"Failed to parse response: {str(parse_error)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error="Failed to parse AI response"
            )
        
        # Validate that we have exactly 10 insights
        if not parsed_response.insights or len(parsed_response.insights) != 10:
            logger.warning(f"Expected exactly 10 insights, got {len(parsed_response.insights) if parsed_response.insights else 0}")
            
            # If we don't have exactly 10, attempt one more generation
            if not parsed_response.insights or len(parsed_response.insights) < 10:
                logger.info("Attempting second generation to reach closer to 10 insights")
                try:
                    # Run agent again with emphasis on generating more insights
                    retry_message = (
                        f"=== BEGIN USER DATA JSON ===\n{user_data_json}\n=== END USER DATA JSON ===\n\n"
                        "You must generate EXACTLY 10 personalized AI prompts. You previously generated "
                        f"{len(parsed_response.insights) if parsed_response.insights else 0} insights. "
                        "Generate 10 more prompts that are different from what you already provided. "
                        "These should be questions that move their thinking forward, written in their own voice. "
                        "Study their conversations, notes, and crystal quotes to match their exact speaking patterns. "
                        "Make each prompt concise (max 20 words) and highly intentional. "
                        "CRITICAL: Do NOT mention user IDs, system identifiers, or any technical references in the prompts. "
                        "Focus only on meaningful content, thoughts, and personal insights from their conversations, notes, and projects."
                    )
                    
                    retry_response = agent.run(retry_message)
                    
                    # Extract retry response text
                    if hasattr(retry_response, 'text'):
                        retry_response_text = retry_response.text
                    elif hasattr(retry_response, 'get_content_as_string'):
                        retry_response_text = retry_response.get_content_as_string()
                    else:
                        retry_response_text = str(retry_response)
                    
                    # Parse retry response
                    retry_parsed = AmbientInsightsResponse.parse_raw(retry_response_text)
                    
                    # Combine insights from both generations
                    if retry_parsed.insights:
                        if parsed_response.insights:
                            parsed_response.insights.extend(retry_parsed.insights)
                        else:
                            parsed_response.insights = retry_parsed.insights
                        logger.info(f"Combined insights: {len(parsed_response.insights)} total")
                    
                except Exception as retry_error:
                    logger.error(f"Retry generation failed: {str(retry_error)}")
                    # Continue with whatever we have from the first generation
            
            # If we still have more than 10, truncate to exactly 10
            if parsed_response.insights and len(parsed_response.insights) > 10:
                parsed_response.insights = parsed_response.insights[:10]
                logger.info("Truncated combined insights to exactly 10")
            
            # If we still don't have exactly 10, just pass along what we have
            if not parsed_response.insights or len(parsed_response.insights) < 10:
                logger.info(f"Passing along {len(parsed_response.insights) if parsed_response.insights else 0} insights as generated")
        
        # Save the insights to Convex with error handling
        if parsed_response.insights:
            try:
                logger.debug(f"Preparing to save {len(parsed_response.insights)} insights for user {request.user_id}")
                insights_data = [{
                    "title": insight.title,
                    "content": insight.content,
                    "category": getattr(insight, 'category', 'auto_generated'),
                    "recommendation": getattr(insight, 'recommendation', '')
                } for insight in parsed_response.insights]
                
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

        return parsed_response

    except Exception as e:
        logger.error(f"Unexpected error generating ambient insights: {str(e)}", exc_info=True)
        return AmbientInsightsResponse(
            status="error",
            insights=None,
            error="An unexpected error occurred while generating insights"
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
