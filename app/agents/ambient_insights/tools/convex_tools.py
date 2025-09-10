"""
Convex Tools for Insight Agents

Provides Agno Function tools that wrap existing Convex API calls.
These tools allow insight agents to access user data and save insights
using the same infrastructure as the original ambient_insights_agent.py.
"""

import logging
import json
from typing import Dict, Any, List
from agno.tools import Function

# Import the same Convex functions used by the original ambient_insights_agent.py
from app.convex_toolkit.api.smart_note_convex import get_notes_by_user
from app.convex_toolkit.api.persona_convex import get_persona_convex
from app.convex_toolkit.api.chat_convex import get_user_conversations
from app.convex_toolkit.api.users import save_insights, get_ambient_data_bundle

logger = logging.getLogger(__name__)


async def _get_user_data_bundle_impl(user_id: str) -> Dict[str, Any]:
    """
    Implementation function for getting user data bundle.
    Uses the exact same logic as the original ambient_insights_agent.py.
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


async def _save_insights_impl(user_id: str, insights: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Implementation function for saving insights to Convex.
    Uses the exact same logic as the original ambient_insights_agent.py.
    """
    try:
        logger.debug(f"Preparing to save {len(insights)} insights for user {user_id}")
        
        # Format insights data the same way as the original
        insights_data = [{
            "title": insight.get("title", ""),
            "content": insight.get("content", ""),
            "category": insight.get("category", "auto_generated"),
            "recommendation": insight.get("recommendation", "")
        } for insight in insights]
        
        logger.debug(f"Calling save_insights with data: {json.dumps(insights_data, indent=2)}")
        
        save_result = await save_insights(
            user_id=user_id,
            insights=insights_data
        )
        
        logger.info(f"Successfully saved {len(insights_data)} insights for user {user_id}")
        logger.debug(f"Save result: {json.dumps(save_result, indent=2) if save_result else 'No result'}")
        
        return {"success": True, "saved_count": len(insights_data), "result": save_result}
        
    except Exception as save_error:
        logger.error(f"Error saving insights to Convex: {str(save_error)}", exc_info=True)
        return {"success": False, "error": str(save_error)}


async def _get_user_notes_impl(user_id: str) -> Dict[str, Any]:
    """
    Implementation function for getting user notes.
    """
    try:
        result = await get_notes_by_user(user_id)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error fetching notes for user {user_id}: {str(e)}")
        return {"success": False, "error": str(e)}




async def _get_user_persona_impl(user_id: str) -> Dict[str, Any]:
    """
    Implementation function for getting user persona.
    """
    try:
        result = await get_persona_convex(user_id)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error fetching persona for user {user_id}: {str(e)}")
        return {"success": False, "error": str(e)}


async def _get_user_conversations_impl(user_id: str) -> Dict[str, Any]:
    """
    Implementation function for getting user conversations.
    """
    try:
        result = await get_user_conversations(user_id)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"Error fetching conversations for user {user_id}: {str(e)}")
        return {"success": False, "error": str(e)}


# Agno Function tools that agents can use
get_user_data_bundle = Function(
    name="get_user_data_bundle",
    description="Get comprehensive user data bundle including notes, conversations, and persona information. Uses the same endpoint as the original ambient insights agent.",
    parameters={
        "user_id": {
            "type": "string",
            "description": "The ID of the user to fetch data for"
        }
    },
    function=_get_user_data_bundle_impl
)

save_user_insights = Function(
    name="save_user_insights",
    description="Save generated insights to Convex database. Uses the same format and endpoint as the original ambient insights agent.",
    parameters={
        "user_id": {
            "type": "string",
            "description": "The ID of the user to save insights for"
        },
        "insights": {
            "type": "array",
            "description": "List of insight objects with title, content, category, and recommendation fields",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                    "category": {"type": "string"},
                    "recommendation": {"type": "string"}
                }
            }
        }
    },
    function=_save_insights_impl
)

get_user_notes = Function(
    name="get_user_notes",
    description="Get user's notes from the Convex database.",
    parameters={
        "user_id": {
            "type": "string",
            "description": "The ID of the user to fetch notes for"
        }
    },
    function=_get_user_notes_impl
)


get_user_persona = Function(
    name="get_user_persona",
    description="Get user's persona information from the Convex database.",
    parameters={
        "user_id": {
            "type": "string",
            "description": "The ID of the user to fetch persona for"
        }
    },
    function=_get_user_persona_impl
)

get_user_conversations = Function(
    name="get_user_conversations",
    description="Get user's conversations from the Convex database.",
    parameters={
        "user_id": {
            "type": "string",
            "description": "The ID of the user to fetch conversations for"
        }
    },
    function=_get_user_conversations_impl
)

# List of all available Convex tools for easy import by other agents
CONVEX_TOOLS = [
    get_user_data_bundle,
    save_user_insights,
    get_user_notes,
    get_user_persona,
    get_user_conversations
]
