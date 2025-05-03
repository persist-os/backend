import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def save_instagram_token(
    user_id: str,
    instagram_id: str,
    username: str,
    access_token: str,
    refresh_token: str,
) -> Dict[str, Any]:
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "instagramId": instagram_id,
        "username": username,
        "accessToken": access_token,
        "refreshToken": refresh_token,
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api("api/saveInstagramToken", method="POST", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    
def get_instagram_token(
    user_id: str,
) -> Dict[str, Any]:
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the query
    args = {
        "userId": user_id,
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api("getInstagramToken", method="GET", args=args)

        # Return the response
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)