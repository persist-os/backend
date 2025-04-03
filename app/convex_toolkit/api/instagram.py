import os
from typing import Dict, Any
from requests import post
from app.config import CONVEX_HTTP_URL
from .base import format_api_response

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

    mutation_name = "saveInstagramToken"  # Replace with your actual mutation name

    try:
        # Construct the full URL for the mutation
        full_url = f"{CONVEX_HTTP_URL}/mutation/{mutation_name}"

        # Prepare the arguments for the mutation
        args = {
            "user_id": user_id,
            "instagram_id": instagram_id,
            "username": username,
            "access_token": access_token,
            "refresh_token": refresh_token,
        }

        # Make the POST request to the Convex mutation
        response = post(full_url, json=args)

        # Check if the request was successful
        if response.status_code == 200:
            return format_api_response(True, data=response.json())
        else:
            error_msg = f"Request failed with status code {response.status_code}: {response.text}"
            return format_api_response(False, error=error_msg)

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)