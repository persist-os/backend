import json
from typing import Optional, Dict, Any, Union
from app.convex_toolkit import ConvexToolkit
import logging
from app.convex_toolkit.api.persona_convex import get_persona_convex
from app.agents.persona_crystallization.services.persona_injection_service import get_crystallized_persona_for_user, format_crystallized_insights_for_llm

logger = logging.getLogger(__name__)
convex_toolkit = ConvexToolkit()


async def get_user_info_and_persona(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Fetches user and persona information from Convex API.

    Args:
        user_id: The ID of the user to fetch.

    Returns:
        A dictionary containing the user and persona info, or None if fetching fails.
        Format: {"user": {...}, "persona": {...}}
    """
    # Log the user ID being requested
    logger.info(f"Fetching user info for user_id: {user_id}")
    
    try:
        user_resp = await convex_toolkit.get_user_by_id(user_id)
        logger.debug(f"User API response: {user_resp!r}")
        user_info = parse_convex_response(user_resp, label="user")
        logger.debug(f"Parsed user info: {user_info!r}")
    except Exception as e:
        logger.error(f"Error fetching user: {e}")
        user_info = None
        
    # NEW: Try to get crystallized insights first, fallback to traditional persona
    persona_info = None
    try:
        logger.info(f"Attempting to fetch crystallized persona for user {user_id}")
        crystallized_persona = await get_crystallized_persona_for_user(user_id)
        
        if crystallized_persona and len(crystallized_persona.insights) > 0:
            logger.info(f"Successfully fetched {len(crystallized_persona.insights)} crystallized insights")
            # Convert crystallized insights to format expected by existing code
            persona_info = {
                "userId": user_id,
                "name": "Crystallized Persona",
                "currentPersona": {
                    "description": format_crystallized_insights_for_llm(crystallized_persona.insights)
                },
                "futureVision": {
                    "description": f"Dynamic persona evolving from {len(crystallized_persona.insights)} insights with {crystallized_persona.total_confidence:.2f} confidence"
                },
                "crystallized": True,
                "insights_count": len(crystallized_persona.insights),
                "last_updated": crystallized_persona.last_updated
            }
            logger.info(f"Using crystallized persona with {len(crystallized_persona.insights)} insights")
        else:
            logger.info("No crystallized insights found, falling back to traditional persona")
            raise Exception("No crystallized insights available")
            
    except Exception as e:
        logger.info(f"Crystallized persona fetch failed, using traditional persona: {e}")
        try:
            persona_info = await get_persona_convex(user_id)
            logger.debug(f"Traditional persona API response: {persona_info!r}")
            if persona_info:
                logger.info(f"Successfully fetched traditional persona info with structure: {type(persona_info)}")
                logger.debug(f"Fetched traditional persona details: {persona_info!r}")
            else:
                logger.warning(f"Failed to fetch traditional persona, got None.")
        except Exception as fallback_error:
            logger.error(f"Error fetching traditional persona: {fallback_error}")
            persona_info = None
        
    if user_info or persona_info:
        result = {"user": user_info, "persona": persona_info}
        logger.info(f"Assembled user and persona info successfully")
        logger.debug(f"Final user info object: {result!r}")
        return result
    
    logger.warning(f"No user or persona info found for user_id: {user_id}")
    return None


def parse_convex_response(response, label: str = "object") -> Optional[Dict[str, Any]]:
    """
    Parse Convex response to extract relevant data.

    Args:
        response: The Convex response to parse.
        label: The label for the parsed data ("user" or "persona").

    Returns:
        The parsed data, or None if parsing fails.
    """
    # Handle user data format
    if label == "user":
        if isinstance(response, dict):
            if "email" in response:
                logger.info("Received direct user object")
                return response
            if response.get("success") and response.get("data"):
                logger.info("Found user data in dict response")
                return response["data"]
        elif isinstance(response, str):
            try:
                parsed = json.loads(response)
                if isinstance(parsed, dict) and "email" in parsed:
                    logger.info("Parsed user object from JSON")
                    return parsed
                if isinstance(parsed, dict) and parsed.get("success") and parsed.get("data"):
                    logger.info("Found user data in wrapped response")
                    return parsed["data"]
            except json.JSONDecodeError:
                logger.error(f"Failed to parse user response: {response}")
    
    # Handle persona data format (which comes as a list or direct object)
    elif label == "persona":
        # Handle list format directly - return the first persona if it's a list
        if isinstance(response, list) and len(response) > 0:
            logger.info("Found persona data in list format, returning first item")
            return response[0]
        
        # Handle direct persona object format with currentPersona/futureVision fields
        if isinstance(response, dict):
            # Direct persona object format
            if "currentPersona" in response and "futureVision" in response:
                logger.info("Found direct persona object with currentPersona field")
                # Create a structure matching what our code expects
                structured_persona = {
                    "userId": response.get("userId"),
                    "name": response.get("name"),
                    "currentPersona": {"description": response.get("currentPersona")},
                    "futureVision": {"description": response.get("futureVision")}
                }
                return structured_persona
            # Wrapped response format
            if response.get("success") and isinstance(response.get("data"), list) and len(response.get("data", [])) > 0:
                logger.info("Found persona list in dict response, returning first item")
                return response["data"][0]
        
        # Try to parse string response
        elif isinstance(response, str):
            try:
                parsed = json.loads(response)
                # Check for direct persona object
                if isinstance(parsed, dict) and "currentPersona" in parsed and "futureVision" in parsed:
                    logger.info("Parsed direct persona object from JSON")
                    # Create a structure matching what our code expects
                    structured_persona = {
                        "userId": parsed.get("userId"),
                        "name": parsed.get("name"),
                        "currentPersona": {"description": parsed.get("currentPersona")},
                        "futureVision": {"description": parsed.get("futureVision")}
                    }
                    return structured_persona
                if isinstance(parsed, list) and len(parsed) > 0:
                    logger.info("Parsed persona list from JSON, returning first item")
                    return parsed[0]
                if isinstance(parsed, dict) and parsed.get("success") and isinstance(parsed.get("data"), list) and len(parsed.get("data", [])) > 0:
                    logger.info("Found persona list in wrapped response, returning first item")
                    return parsed["data"][0]
            except json.JSONDecodeError:
                logger.error(f"Failed to parse persona response: {response}")
    
    # General case for other types of data
    else:
        if isinstance(response, dict):
            if response.get("success") and response.get("data"):
                logger.info(f"Found {label} data in dict response")
                return response["data"]
        elif isinstance(response, str):
            try:
                parsed = json.loads(response)
                if isinstance(parsed, dict) and parsed.get("success") and parsed.get("data"):
                    logger.info(f"Found {label} data in wrapped response")
                    return parsed["data"]
            except json.JSONDecodeError:
                logger.error(f"Failed to parse {label} response: {response}")
    
    logger.error(f"Unrecognized {label} format: {response}")
    return None


def format_user_info(input_text: str, user_info: Optional[Union[Dict[str, Any], str]] = None, persona_section: Optional[str] = None) -> str:
    """
    Formats user information into a structured text format for the agent context.
    
    Args:
        input_text: The original user message
        user_info: User and persona information dictionary
        
    Returns:
        Formatted text with user context and the original message
    """
    if not user_info:
        return input_text
    
    try:
        # User section
        user_section = ""
        user = user_info.get("user") if isinstance(user_info, dict) else None
        if user:
            user_section = (
                f"User Info:\n"
                f"  Name: {user.get('name', 'N/A')}\n"
                f"  Email: {user.get('email', 'N/A')}\n"
                f"  User ID: {user.get('userId', 'N/A')}\n"
            )
        else:
            user_section = "User Info: Not provided\n"

        # Persona section
        persona_section = ""
        persona = user_info.get("persona") if isinstance(user_info, dict) else None
        if persona:
            if isinstance(persona, list):
                persona_section = "Personas:\n"
                for idx, p in enumerate(persona, 1):
                    persona_section += (
                        f"  Persona {idx}:\n"
                        f"    Current Name: {p.get('current_name', p.get('name', 'N/A'))}\n"
                        f"    Future Name: {p.get('future_name', 'N/A')}\n"
                        f"    Current Description: {p.get('current_description', p.get('currentPersona', {}).get('description', 'N/A'))}\n"
                        f"    Future Vision: {p.get('future_description', p.get('futureVision', {}).get('description', 'N/A'))}\n"
                        f"    Content Tone: {p.get('content_tone', 'N/A')}\n"
                        f"    Content Voice: {p.get('content_voice', 'N/A')}\n"
                        f"    Content Formats: {', '.join(p.get('content_formats', []))}\n"
                        f"    Primary Topics: {', '.join(p.get('primary_topics', []))}\n"
                        f"    Audience: {p.get('audience_type', 'N/A')}\n"
                        f"    Unique Value: {p.get('unique_value', 'N/A')}\n"
                    )
            elif isinstance(persona, dict):
                persona_section = (
                    "Persona:\n"
                    f"  Current Name: {persona.get('current_name', persona.get('name', 'N/A'))}\n"
                    f"  Future Name: {persona.get('future_name', 'N/A')}\n"
                    f"  Current Description: {persona.get('current_description', persona.get('currentPersona', {}).get('description', 'N/A'))}\n"
                    f"  Future Vision: {persona.get('future_description', persona.get('futureVision', {}).get('description', 'N/A'))}\n"
                    f"  Content Tone: {persona.get('content_tone', 'N/A')}\n"
                    f"  Content Voice: {persona.get('content_voice', 'N/A')}\n"
                    f"  Content Formats: {', '.join(persona.get('content_formats', []))}\n"
                    f"  Primary Topics: {', '.join(persona.get('primary_topics', []))}\n"
                    f"  Secondary Topics: {', '.join(persona.get('secondary_topics', []))}\n"
                    f"  Audience: {persona.get('audience_type', 'N/A')}\n"
                    f"  Unique Value: {persona.get('unique_value', 'N/A')}\n"
                    f"  Goals: {', '.join(persona.get('goals', []))}\n"
                )
            else:
                persona_section = f"Persona: {str(persona)}\n"
        else:
            persona_section = "Persona: Not provided\n"

        return f"[Context]\n{user_section}{persona_section}\n\n{input_text}"
    except Exception as e:
        logger.error(f"Error formatting user info: {str(e)}")
        return f"[User Info: Error processing user data]\n\n{input_text}"
