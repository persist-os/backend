"""
Ambient Insights Agent

Generates strategic insights by analyzing user data from multiple sources including notes, conversations, and persona information.
"""

import logging
from typing import Dict, Any
import json

from app.agents.agent_factory import create_agent_invocation, AgentConfig
from app.models.agent_invocation_models import AgentInvocationConfig
from app.models.ambient_insights_models import AmbientInsightRequest, AmbientInsightsResponse
from app.convex_toolkit.api.users import save_insights, get_ambient_data_bundle
from pydantic import BaseModel

logger = logging.getLogger(__name__)


async def _get_user_data(user_id: str) -> Dict[str, Any]:
    """
    Fetch all user context for Ambient Insights agent in one call using the ambient-data-bundle endpoint.
    Robust error handling ensures system never fails due to data fetch issues.
    """
    try:
        result = await get_ambient_data_bundle(user_id)

        if result.get("success") and "data" in result:
            user_data = result["data"]
            user_data["user_id"] = user_id
            user_data["sources_used"] = list(user_data.keys())
            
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
        user_data = await _get_user_data(request.user_id)
        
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

        # Create invocation with Pydantic output schema (Gold Standard pattern)
        try:
            invocation = create_agent_invocation(
                user_id=request.user_id,
                invocation_config=AgentInvocationConfig(
                    user_id=request.user_id,
                    post_actions=[]  # No post actions for insights generation
                ),
                agent_config=AgentConfig(
                    agent_type="ambient_insights",
                    provider="google",  # MANDATE: Always Google for structured output
                    model_id="gemini-2.0-flash-exp",
                    output_schema=AmbientInsightsResponse,  # Pydantic model as schema
                    additional_context={"user_data": user_data}
                )
            )
        except Exception as agent_error:
            logger.error(f"Failed to create agent invocation: {str(agent_error)}", exc_info=True)
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                greetings=None,
                error="Failed to create AI agent"
            )

        user_message = (
            f"=== BEGIN USER DATA JSON ===\n{user_data_json}\n=== END USER DATA JSON ===\n\n"
            "Based on the user data above, generate EXACTLY 10 personalized AI prompts that the user might ask themselves, "
            "written in their own voice and tone, PLUS EXACTLY 3 sophisticated greetings that show deep understanding of who they are. "
            "Study their conversations, notes, and crystal quotes to match their exact speaking patterns and vocabulary. "
            "Never suggest revisiting topics already discussed - always suggest the NEXT step or new angle. "
            "Make each prompt concise (max 20 words) and highly intentional. "
            "Greetings should be 8-15 word observations (not questions) that reveal insight into their patterns, interests, or thinking style. "
            "CRITICAL: Do NOT mention user IDs, system identifiers, or any technical references. "
            "Focus only on meaningful content, thoughts, and personal insights."
        )

        try:
            # Execute - Google returns Pydantic model directly (Gold Standard pattern)
            result = await invocation.execute(input=user_message)
        except Exception as run_error:
            logger.error(f"Failed to execute agent: {str(run_error)}", exc_info=True)
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                greetings=None,
                error="Failed to generate insights"
            )

        # Extract Pydantic model from result (Gold Standard pattern)
        try:
            parsed_response = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
            
            # Validate it's a Pydantic model
            if not isinstance(parsed_response, BaseModel):
                logger.error(f"Expected Pydantic model, got {type(parsed_response)}")
                # Try manual parsing as fallback
                if hasattr(result.run_output, 'content'):
                    raw_content = str(result.run_output.content)
                else:
                    raw_content = str(result.run_output)
                parsed_response = AmbientInsightsResponse.parse_raw(raw_content)
            
            # Ensure it's the correct type
            if not isinstance(parsed_response, AmbientInsightsResponse):
                parsed_response = AmbientInsightsResponse.model_validate(parsed_response.model_dump() if hasattr(parsed_response, 'model_dump') else parsed_response)
                
        except Exception as parse_error:
            logger.error(f"Failed to extract/parse response: {str(parse_error)}", exc_info=True)
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                greetings=None,
                error="Failed to parse AI response"
            )
        
        if not parsed_response.insights or len(parsed_response.insights) != 10:
            logger.warning(f"Expected exactly 10 insights, got {len(parsed_response.insights) if parsed_response.insights else 0}")
        
        if not parsed_response.greetings or len(parsed_response.greetings) != 3:
            logger.warning(f"Expected exactly 3 greetings, got {len(parsed_response.greetings) if parsed_response.greetings else 0}")
        
        if parsed_response.insights:
            try:
                insights_data = [{
                    "title": insight.title,
                    "content": insight.content,
                    "category": getattr(insight, 'category', 'auto_generated'),
                    "recommendation": getattr(insight, 'recommendation', '')
                } for insight in parsed_response.insights]
                
                greetings_data = parsed_response.greetings if parsed_response.greetings else None
                
                save_result = await save_insights(
                    user_id=request.user_id,
                    insights=insights_data,
                    greetings=greetings_data
                )
                
                logger.info(f"Successfully saved {len(insights_data)} insights and {len(greetings_data) if greetings_data else 0} greetings for user {request.user_id}")
                
            except Exception as save_error:
                logger.error(f"Error saving insights to Convex: {str(save_error)}", exc_info=True)

        return parsed_response

    except Exception as e:
        logger.error(f"Unexpected error generating ambient insights: {str(e)}", exc_info=True)
        return AmbientInsightsResponse(
            status="error",
            insights=None,
            greetings=None,
            error="An unexpected error occurred while generating insights"
        )
