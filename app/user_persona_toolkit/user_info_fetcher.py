import json
from typing import Optional, Dict, Any, List, Union
from app.convex_toolkit import ConvexToolkit
import logging
from app.user_persona_toolkit.crystal_service import CrystalService

logger = logging.getLogger(__name__)
convex_toolkit = ConvexToolkit()


async def get_user_info_and_crystals(user_id: str, max_retries: int = 3, timeout: int = 30) -> Optional[Dict[str, Any]]:
    """
    Fetches user information and crystal data (shards + crystals) from Convex API with robust error handling.

    Args:
        user_id: The ID of the user to fetch.
        max_retries: Maximum number of retry attempts for transient errors
        timeout: Timeout in seconds for each request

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
    
    # Fetch user info with retry logic
    for attempt in range(max_retries):
        try:
            logger.debug(f"Attempting to fetch user info (attempt {attempt + 1}/{max_retries})")
            
            # Wrap user fetch in timeout management
            user_resp = await TimeoutManager.with_timeout(
                convex_toolkit.get_user_by_id(user_id),
                timeout,
                f"user_fetch_attempt_{attempt + 1}",
                cleanup_callback=None
            )
            
            logger.debug(f"User API response: {user_resp!r}")
            user_info = parse_convex_response(user_resp, label="user")
            logger.debug(f"Parsed user info: {user_info!r}")
            logger.info(f"Successfully fetched user info on attempt {attempt + 1}")
            break
            
        except asyncio.CancelledError:
            logger.warning(f"User info fetch cancelled for user {user_id} on attempt {attempt + 1}")
            if attempt == max_retries - 1:
                logger.error(f"User info fetch finally cancelled after {max_retries} attempts for user {user_id}")
            raise  # Re-raise cancellation to allow proper cleanup
            
        except asyncio.TimeoutError:
            logger.warning(f"User info fetch timed out for user {user_id} on attempt {attempt + 1}/{max_retries}")
            if attempt == max_retries - 1:
                logger.error(f"User info fetch finally timed out after {max_retries} attempts for user {user_id}")
            else:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
                
        except Exception as e:
            logger.warning(f"Error fetching user info for user {user_id} on attempt {attempt + 1}/{max_retries}: {e}")
            if attempt == max_retries - 1:
                logger.error(f"User info fetch finally failed after {max_retries} attempts for user {user_id}: {e}")
            else:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
    
    # Fetch crystal data with retry logic
    for attempt in range(max_retries):
        try:
            logger.debug(f"Attempting to fetch crystal data (attempt {attempt + 1}/{max_retries})")
            
            # Wrap crystal fetch in timeout management
            crystal_data = await TimeoutManager.with_timeout(
                CrystalService.get_user_crystals_and_shards(user_id, shard_limit=10, crystal_limit=5),
                timeout,
                f"crystal_fetch_attempt_{attempt + 1}",
                cleanup_callback=None
            )
            
            logger.debug(f"Crystal data response: {crystal_data!r}")
            if crystal_data:
                logger.info(f"Successfully fetched crystal data with {len(crystal_data.get('shards', []))} shards and {len(crystal_data.get('crystals', []))} crystals on attempt {attempt + 1}")
                logger.debug(f"Fetched crystal details: {crystal_data!r}")
            else:
                logger.warning(f"Crystal data fetch returned None on attempt {attempt + 1}")
            break
            
        except asyncio.CancelledError:
            logger.warning(f"Crystal data fetch cancelled for user {user_id} on attempt {attempt + 1}")
            if attempt == max_retries - 1:
                logger.error(f"Crystal data fetch finally cancelled after {max_retries} attempts for user {user_id}")
            # Don't re-raise cancellation for crystal data - it's optional
            break
            
        except asyncio.TimeoutError:
            logger.warning(f"Crystal data fetch timed out for user {user_id} on attempt {attempt + 1}/{max_retries}")
            if attempt == max_retries - 1:
                logger.error(f"Crystal data fetch finally timed out after {max_retries} attempts for user {user_id}")
            else:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
                
        except Exception as e:
            logger.warning(f"Error fetching crystal data for user {user_id} on attempt {attempt + 1}/{max_retries}: {e}")
            if attempt == max_retries - 1:
                logger.error(f"Crystal data fetch finally failed after {max_retries} attempts for user {user_id}: {e}")
            else:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
    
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

        # Crystal data section - use the new crystal formatting
        crystal_data = user_info.get("crystals") if isinstance(user_info, dict) else None
        if crystal_data:
            # Use the CrystalService formatter with a sensible max length
            # Subtract user section length to account for total context size
            available_length = 4000 - len(user_section) - len(f"\n\n{input_text}")
            crystal_formatted = CrystalService.format_crystal_context("", crystal_data, max_length=available_length)
            # Remove the empty input_text and user message header from crystal formatter
            crystal_formatted = crystal_formatted.replace("\n\n=== USER MESSAGE ===\n", "")
            return f"{user_section}{crystal_formatted}\n\n{input_text}"
        else:
            # No crystal data available
            return f"{user_section}[No crystal data available]\n\n{input_text}"

    except Exception as e:
        logger.error(f"Error formatting user info: {str(e)}")
        return f"[User Info: Error processing user data]\n\n{input_text}"


def format_crystal_context(input_text: str, crystal_data: Optional[Dict[str, Any]] = None, max_length: int = 4000) -> str:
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
