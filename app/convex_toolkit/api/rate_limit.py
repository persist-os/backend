"""
Functions for interacting with Convex HTTP action endpoints related to rate limiting.

This module provides functions to:
- Store rate limit data in Convex
- Retrieve rate limit data from Convex

It follows the same pattern as the API keys toolkit functions.
"""
import httpx
import logging
import time
from typing import Dict, List, Optional, Any
from app.config import CONVEX_HTTP_URL

logger = logging.getLogger(__name__)

# --- Constants ---
CONVEX_RATE_LIMIT_GET_ENDPOINT = "/getRateLimitData"
CONVEX_RATE_LIMIT_ADD_ENDPOINT = "/addRateLimitRequest"
DEFAULT_TIMEOUT = 5.0  # Lower timeout for rate limiting operations
# ---

async def get_rate_limit_data(rate_limit_key: str, window_start: float) -> Optional[List[float]]:
    """
    Retrieves rate limit data from Convex.
    
    Args:
        rate_limit_key: The unique identifier for the rate limit (user_id:date)
        window_start: The timestamp (seconds since epoch) marking the start of the window
        
    Returns:
        List of timestamps for requests in the current window, or None if there was an error
    """
    if not CONVEX_HTTP_URL:
        logger.error("Convex URL not configured for rate limit data retrieval.")
        return None
        
    # Parse the rate_limit_key which is expected to be in format "user_id:date" or similar
    # We need to transform this to "ratelimit:user_id:date" for Convex
    parts = rate_limit_key.split(":")
    user_id = parts[0]  # First part is always user_id
    resource = parts[1] if len(parts) > 1 else "default"  # Second part is resource/date
    
    # Format the ID as expected by Convex: "ratelimit:user_id:resource"
    convex_id = f"ratelimit:{user_id}:{resource}"
    
    url = f"{CONVEX_HTTP_URL}{CONVEX_RATE_LIMIT_GET_ENDPOINT}"
    headers = {"Content-Type": "application/json"}
    
    payload = {
        "id": convex_id,
        "window_start": window_start
    }
    
    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to fetch rate limit data from Convex: {response.status_code}")
                return None
                
            data = response.json()
            timestamps = data.get("timestamps", [])
            return timestamps
            
    except httpx.TimeoutException:
        logger.error(f"Timeout calling Convex rate limit endpoint {CONVEX_RATE_LIMIT_GET_ENDPOINT}")
        return None
    except Exception as e:
        logger.error(f"Error fetching rate limit data from Convex: {str(e)}")
        return None
        
async def add_rate_limit_request(rate_limit_key: str, timestamp: float) -> bool:
    """
    Stores a rate limit request timestamp in Convex.
    
    Args:
        rate_limit_key: The unique identifier for the rate limit (user_id:date)
        timestamp: The timestamp (seconds since epoch) of the request
        
    Returns:
        True if successfully stored, False otherwise
    """
    if not CONVEX_HTTP_URL:
        logger.error("Convex URL not configured for rate limit data storage.")
        return False
        
    # Parse the rate_limit_key which is expected to be in format "user_id:date" or similar
    # We need to transform this to "ratelimit:user_id:date" for Convex
    parts = rate_limit_key.split(":")
    user_id = parts[0]  # First part is always user_id
    resource = parts[1] if len(parts) > 1 else "default"  # Second part is resource/date
    
    # Format the ID as expected by Convex: "ratelimit:user_id:resource"
    convex_id = f"ratelimit:{user_id}:{resource}"
        
    url = f"{CONVEX_HTTP_URL}{CONVEX_RATE_LIMIT_ADD_ENDPOINT}"
    headers = {"Content-Type": "application/json"}
    
    # The timestamp is all we need to send - the Convex endpoint handles the rest
    payload = {
        "id": convex_id,
        "timestamp": timestamp
    }
    
    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to store rate limit data in Convex: {response.status_code}")
                return False
                
            return True
            
    except httpx.TimeoutException:
        logger.error(f"Timeout calling Convex rate limit endpoint {CONVEX_RATE_LIMIT_ADD_ENDPOINT}")
        return False
    except Exception as e:
        logger.error(f"Error storing rate limit data in Convex: {str(e)}")
        return False
