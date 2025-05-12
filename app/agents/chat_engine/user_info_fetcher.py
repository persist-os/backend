import json
from typing import Optional, Dict, Any, List, Union
from app.convex_toolkit import ConvexToolkit
import logging

convex_toolkit = ConvexToolkit()

def parse_convex_response(response, label: str = "object") -> Optional[Dict[str, Any]]:
    """
    Parse Convex response to extract relevant data.

    Args:
    response: The Convex response to parse.
    label: The label for the parsed data.

    Returns:
    The parsed data, or None if parsing fails.
    """
    if isinstance(response, dict):
        if "email" in response:
            logging.info(f"Received direct {label} object")
            return response
        if response.get("success") and response.get("data"):
            logging.info(f"Found {label} data in dict response")
            return response["data"]
    elif isinstance(response, str):
        try:
            parsed = json.loads(response)
            if isinstance(parsed, dict) and "email" in parsed:
                logging.info(f"Parsed {label} object from JSON")
                return parsed
            if isinstance(parsed, dict) and parsed.get("success") and parsed.get("data"):
                logging.info(f"Found {label} data in wrapped response")
                return parsed["data"]
        except json.JSONDecodeError:
            logging.error(f"Failed to parse {label} response: {response}")
    logging.error(f"Unrecognized {label} format: {response}")
    return None

async def get_user_info(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Async: Fetch user and persona info from Convex sequentially.

    Args:
    user_id: The ID of the user to fetch.

    Returns:
    A dictionary containing the user and persona info, or None if fetching fails.
    """
    try:
        user_resp = await convex_toolkit.get_user_by_id(user_id)
        user_info = parse_convex_response(user_resp, label="user")
    except Exception as e:
        logging.error(f"Error fetching user: {e}")
        user_info = None
    try:
        persona_resp = await convex_toolkit.get_persona(user_id)
        persona_info = persona_resp  # Return the full response, not parsed/filtered
    except Exception as e:
        logging.error(f"Error fetching persona: {e}")
        persona_info = None
    if user_info or persona_info:
        return {"user": user_info, "persona": persona_info}
    return None
