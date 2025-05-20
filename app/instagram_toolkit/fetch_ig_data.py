import httpx
import json
import logging
from typing import Dict, Any, Optional
import os

logger = logging.getLogger(__name__)

# Instagram Graph API base URL
INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def fetch_ig_data(endpoint: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Fetch data from Instagram Graph API using a long-lived access token.
    
    Args:
        endpoint: The API endpoint to call
        params: Query parameters to include in the request
        
    Returns:
        Dict containing the API response or error information
        
    Raises:
        Exception: If the API request fails
    """
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    if not access_token:
        error_msg = "INSTAGRAM_ACCESS_TOKEN not set in environment variables!"
        logger.error(error_msg)
        raise RuntimeError(error_msg)
    
    # Add access token to parameters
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
                
                error_msg = f"Instagram API error: {response.status_code} - {error_data.get('error', {}).get('message', 'Unknown error')}"
                logger.error(f"{error_msg} for endpoint {endpoint}")
                
                # Raise an exception with detailed error information
                raise httpx.HTTPStatusError(
                    message=error_msg,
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
        raise e