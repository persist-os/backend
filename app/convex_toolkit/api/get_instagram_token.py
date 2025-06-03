import os
from typing import Dict, Any
import httpx
from app.config import CONVEX_HTTP_URL
from .base import format_api_response

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def get_instagram_token(
    user_id: str,
) -> Dict[str, Any]:
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    try:
        # Use the new Convex HTTP Action endpoint
        url = f"{CONVEX_HTTP_URL}/getInstagramTokens?userId={user_id}"
        async with httpx.AsyncClient() as client:
            response = await client.get(url)
            
            if response.status_code != 200:
                return format_api_response(False, error=f"Failed to fetch Instagram tokens: {response.status_code}")
            
            token_data = response.json()
            if not token_data.get("success"):
                return format_api_response(False, error="Failed to fetch Instagram tokens")
            
            tokens = token_data.get("tokens", [])
            if not tokens or len(tokens) == 0:
                return format_api_response(False, error="No Instagram tokens found")
            
            # Return the first token
            return format_api_response(True, data=tokens[0])

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)