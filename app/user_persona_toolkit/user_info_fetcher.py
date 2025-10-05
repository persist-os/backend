import json
from typing import Optional, Dict, Any, List, Union
from app.convex_toolkit import ConvexToolkit
import logging
from app.user_persona_toolkit.crystal_service import CrystalService
from app.agents.persona_crystallization.crystal_intelligence import observe_crystals

logger = logging.getLogger(__name__)
convex_toolkit = ConvexToolkit()


@observe_crystals(context="chat")
async def get_user_info_and_crystals(
    user_id: str, 
    max_retries: int = 3, 
    timeout: int = 30,
    shard_limit: int = 10,
    crystal_limit: int = 5
) -> Optional[Dict[str, Any]]:
    """
    Fetches user information and crystal data (shards + crystals) from Convex API with robust error handling.

    Args:
        user_id: The ID of the user to fetch.
        max_retries: Maximum number of retry attempts for transient errors
        timeout: Timeout in seconds for each request
        shard_limit: Number of recent shards to fetch (default: 10)
        crystal_limit: Number of recent crystals to fetch (default: 5)

    Returns:
        A dictionary containing user info and crystal data, or None if fetching fails.
        Format: {"user": {...}, "crystals": {"user_id": str, "shards": [...], "crystals": [...]}}
    """
    import asyncio
    from app.utility.async_resource_manager import TimeoutManager
    
    # Log the user ID being requested
    logger.info(f"Fetching user info and crystals for user_id: {user_id}")
    
    user_info = None
    crystal_data = None
    
    # Fetch user info using centralized retry policy; no local retry loop
    try:
        user_resp = await TimeoutManager.with_timeout(
            convex_toolkit.get_user_by_id(user_id),
            timeout,
            "user_fetch",
            cleanup_callback=None
        )
        logger.debug(f"User API response: {user_resp!r}")
        user_info = parse_convex_response(user_resp, label="user")
        logger.debug(f"Parsed user info: {user_info!r}")
        if user_info:
            logger.info("Successfully fetched user info")
    except asyncio.CancelledError:
        logger.warning(f"User info fetch cancelled for user {user_id}")
        raise
    except asyncio.TimeoutError:
        logger.warning(f"User info fetch timed out for user {user_id}")
    except Exception as e:
        logger.warning(f"Error fetching user info for user {user_id}: {e}")
    
    # Fetch crystal data using centralized retry policy; no local retry loop
    try:
        crystal_data = await TimeoutManager.with_timeout(
            CrystalService.get_user_crystals_and_shards(user_id, shard_limit=shard_limit, crystal_limit=crystal_limit),
            timeout,
            "crystal_fetch",
            cleanup_callback=None
        )
        if crystal_data:
            logger.info(
                f"Successfully fetched crystal data with {len(crystal_data.get('shards', []))} shards and {len(crystal_data.get('crystals', []))} crystals"
            )
            logger.debug(f"Fetched crystal details: {crystal_data!r}")
        else:
            logger.warning("Crystal data fetch returned None")
    except asyncio.CancelledError:
        logger.warning(f"Crystal data fetch cancelled for user {user_id}")
        # Don't re-raise cancellation for crystal data - it's optional
    except asyncio.TimeoutError:
        logger.warning(f"Crystal data fetch timed out for user {user_id}")
    except Exception as e:
        logger.warning(f"Error fetching crystal data for user {user_id}: {e}")
    
    # Return result if we have at least some data
    if user_info or crystal_data:
        result = {"user": user_info, "crystals": crystal_data}
        logger.info(f"Assembled user and crystal info successfully (user: {'✓' if user_info else '✗'}, crystals: {'✓' if crystal_data else '✗'})")
        logger.debug(f"Final user info object: {result!r}")
        return result
    
    logger.warning(f"No user or crystal info found for user_id: {user_id} after all retry attempts")
    return None


# Legacy function for backward compatibility - redirects to new crystal-based approach
async def get_user_info_and_persona(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Legacy function for backward compatibility. Now fetches crystal data instead of persona.
    
    DEPRECATED: Use get_user_info_and_crystals() instead.
    """
    logger.warning("get_user_info_and_persona is deprecated. Use get_user_info_and_crystals() instead.")
    return await get_user_info_and_crystals(user_id)


def parse_convex_response(response, label: str = "object") -> Optional[Dict[str, Any]]:
    """
    Parse Convex response to extract relevant data.

    Args:
        response: The Convex response to parse.
        label: The label for the parsed data ("user" or "persona").

    Returns:
        The parsed data, or None if parsing fails.
    """
    # Normalize obvious error strings early (avoid false positives like "Error: Successfully retrieved data")
    if isinstance(response, str) and response.strip().startswith("Error:"):
        logger.error(f"Received error-like string for {label}: {response}")
        return None

    # If dict envelope contains an error-like message, treat as failure unless success with valid data
    if isinstance(response, dict) and isinstance(response.get("message"), str) and response.get("message", "").startswith("Error:"):
        if not (response.get("success") and response.get("data") is not None):
            logger.error(f"Envelope indicates error for {label}: {response}")
            return None

    # Handle user data format
    if label == "user":
        if isinstance(response, dict):
            if response.get("success") is False:
                logger.error(f"User response indicated failure: {response}")
                return None
            if "email" in response:
                logger.info("Received direct user object")
                return response
            if response.get("success") and isinstance(response.get("data"), dict):
                data = response["data"]
                # Enforce minimal expected structure
                if "email" in data and ("userId" in data or "id" in data):
                    logger.info("Found user data in dict response")
                    return data
                logger.error(f"User data missing required fields: {data!r}")
                return None
        elif isinstance(response, str):
            try:
                parsed = json.loads(response)
                if isinstance(parsed, dict) and parsed.get("success") is False:
                    logger.error(f"Parsed user response indicates failure: {parsed}")
                    return None
                if isinstance(parsed, dict) and "email" in parsed:
                    logger.info("Parsed user object from JSON")
                    return parsed
                if isinstance(parsed, dict) and parsed.get("success") and isinstance(parsed.get("data"), dict):
                    data = parsed["data"]
                    if "email" in data and ("userId" in data or "id" in data):
                        logger.info("Found user data in wrapped response")
                        return data
                    logger.error(f"Wrapped user data missing required fields: {data!r}")
                    return None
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
            if response.get("success") is False:
                logger.error(f"{label} response indicated failure: {response}")
                return None
        elif isinstance(response, str):
            try:
                parsed = json.loads(response)
                if isinstance(parsed, dict) and parsed.get("success") and parsed.get("data"):
                    logger.info(f"Found {label} data in wrapped response")
                    return parsed["data"]
                if isinstance(parsed, dict) and parsed.get("success") is False:
                    logger.error(f"Wrapped {label} response indicated failure: {parsed}")
                    return None
            except json.JSONDecodeError:
                logger.error(f"Failed to parse {label} response: {response}")
    
    logger.error(f"Unrecognized {label} format: {response}")
    return None


def format_user_info(input_text: str, user_info: Optional[Union[Dict[str, Any], str]] = None, persona_section: Optional[str] = None) -> str:
    """
    Formats user information and crystal data into a structured text format for the agent context.
    
    Args:
        input_text: The original user message
        user_info: User and crystal information dictionary with format {"user": {...}, "crystals": {...}}
        persona_section: Deprecated parameter, ignored
        
    Returns:
        Formatted text with user context and crystal data, followed by the original message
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
                f"  User ID: {user.get('userId', 'N/A')}\n\n"
            )
        else:
            user_section = "User Info: Not provided\n\n"

        # Crystal data section - use the enhanced crystal formatting
        crystal_data = user_info.get("crystals") if isinstance(user_info, dict) else None
        if crystal_data:
            # Use the CrystalService formatter with VERY generous max length (250k chars)
            # Aligned with the new context enrichment truncation system
            # Only truncates if crystal data is truly massive (e.g., 50+ crystals with long descriptions)
            available_length = 250000 - len(user_section) - len(f"\n\n{input_text}")
            crystal_formatted = CrystalService.format_crystal_context("", crystal_data, max_length=available_length)
            # Remove the empty input_text and user message header from crystal formatter
            crystal_formatted = crystal_formatted.replace("\n\n=== USER MESSAGE ===\n", "")
            return f"{user_section}{crystal_formatted}\n\n{input_text}"
        else:
            # No crystal data available
            return f"{user_section}[No crystal data available - user may be new or have limited interaction history]\n\n{input_text}"

    except Exception as e:
        logger.error(f"Error formatting user info: {str(e)}")
        return f"[User Info: Error processing user data]\n\n{input_text}"


def format_crystal_context(input_text: str, crystal_data: Optional[Dict[str, Any]] = None, max_length: int = 6000) -> str:
    """
    Direct wrapper for CrystalService.format_crystal_context for backward compatibility.
    
    Args:
        input_text: The original user message
        crystal_data: Crystal data dictionary containing shards and crystals
        max_length: Maximum total character length for the formatted context
        
    Returns:
        Formatted text with crystal context and the original message
    """
    return CrystalService.format_crystal_context(input_text, crystal_data, max_length)
