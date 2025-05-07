import json
from typing import Optional, Dict, Any
from app.convex_toolkit import ConvexToolkit

convex_toolkit = ConvexToolkit()

def get_user_info(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Fetches and parses user information from Convex.

    Parameters:
        user_id (str): The user's unique identifier.

    Returns:
        dict or None: User info dictionary if found, else None.
    """
    try:
        response = convex_toolkit.get_user_by_id(user_id)

        if isinstance(response, dict) and "email" in response:
            print(f"[get_user_info] Received direct user object")
            return response

        if isinstance(response, str):
            try:
                parsed = json.loads(response)
                if isinstance(parsed, dict) and "email" in parsed:
                    print(f"[get_user_info] Parsed user object from JSON")
                    return parsed
                if parsed.get("success") and parsed.get("data"):
                    print(f"[get_user_info] Found user data in wrapped response")
                    return parsed["data"]
            except json.JSONDecodeError:
                print(f"[get_user_info] Failed to parse user info response: {response}")
                return None

        elif isinstance(response, dict):
            if response.get("success") and response.get("data"):
                print(f"[get_user_info] Found user data in dict response")
                return response["data"]

        print(f"[get_user_info] Unrecognized response format: {response}")
        return None

    except Exception as e:
        print(f"[get_user_info] Error fetching user info: {e}")
        return None
