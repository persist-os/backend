import os
from typing import Dict, Any
from requests import get
from app.config import CONVEX_HTTP_URL
from .base import format_api_response

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def get_instagram_token(
    user_id: str,
) -> Dict[str, Any]:
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    query_name = "getInstagramToken"  # Replace with your actual query name

    try:
        # Construct the full URL for the query
        full_url = f"{CONVEX_HTTP_URL}/query/{query_name}"

        # Prepare the arguments for the query
        args = {
            "user_id": user_id,
        }

        # Make the GET request to the Convex query
        response = await get(full_url, params=args)

        # Check if the request was successful
        if response.status_code == 200:
            return format_api_response(True, data=response.json())
        else:
            error_msg = f"Request failed with status code {response.status_code}: {response.text}"
            return format_api_response(False, error=error_msg)

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)