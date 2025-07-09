import httpx
import json
import logging
from typing import Dict, Any, Optional, List
import os

logger = logging.getLogger(__name__)

# Instagram Graph API base URL
INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def fetch_ig_data(endpoint: str, params: Dict[str, Any], access_token: str) -> Dict[str, Any]:
    """
    Fetch data from Instagram Graph API using the provided access token.
    Args:
        endpoint: Instagram Graph API endpoint (e.g., 'me', 'me/media')
        params: Query parameters for the API call
        access_token: The user's Instagram access token
    Returns:
        The JSON response from the API as a dictionary.
    """
    if not access_token:
        raise RuntimeError("We need your Instagram access token to fetch your amazing content! Let's reconnect your account and get you back to creating.")
    params["access_token"] = access_token
    
    # Log the request (without the access token for security)
    safe_params = {k: v for k, v in params.items() if k != "access_token"}
    safe_params["access_token"] = "[REDACTED]"
    logger.info(f"Instagram API request: {INSTAGRAM_API_BASE}/{endpoint} with params: {safe_params}")
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{INSTAGRAM_API_BASE}/{endpoint}", params=params)
            
            # If we get an error response, try to extract the error details
            if response.status_code >= 400:
                error_data = {}
                try:
                    error_data = response.json()
                except Exception:
                    error_data = {"raw_response": response.text[:500]}
                
                if isinstance(error_data, dict):
                    error_msg = f"Instagram API error: {response.status_code} - {error_data}"
                logger.error(f"{error_msg} for endpoint {endpoint}")
                
                # Raise an exception with detailed error information
                raise httpx.HTTPStatusError(
                    message="Your Instagram data is taking a moment to load. Thanks for your patience—great content is worth waiting for!",
                    request=response.request,
                    response=response
                )
            
            # Parse and return the response
            data = response.json()
            return data
            
    except httpx.HTTPStatusError as e:
        # Re-raise HTTP errors to be caught by the caller
        raise e
    except Exception as e:
        # Log and re-raise other exceptions
        logger.error(f"Error in Instagram API request to {endpoint}: {str(e)}")
        raise RuntimeError("Your Instagram data is taking a moment to load. Thanks for your patience—great content is worth waiting for!")