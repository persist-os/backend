import httpx
import os
import logging
from typing import List, Dict, Optional, Any

logger = logging.getLogger(__name__)

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

if not CONVEX_HTTP_URL:
    logger.warning("CONVEX_HTTP_URL environment variable not set. API key functions will fail.")

async def generate_api_key(user_id: str, scopes: Optional[List[str]] = None, rate_tier: Optional[str] = None) -> Dict[str, Any]:
    """Calls the Convex HTTP endpoint to generate a new API key.

    Args:
        user_id: The ID of the user or system the key belongs to.
        scopes: Optional list of access scopes.
        rate_tier: Optional rate limit tier.

    Returns:
        A dictionary containing the generated key details (including plaintext key) or an error.
    """
    if not CONVEX_HTTP_URL:
        return {"error": "Convex HTTP URL not configured"}

    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/api-key"
    payload = {
        "scopes": scopes or [],
        "rate_tier": rate_tier or "standard" # Default tier if not specified
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, json=payload, timeout=10.0)
            response.raise_for_status() # Raise exception for 4xx/5xx status codes
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error generating API key: {e.response.status_code} - {e.response.text}")
            return {"error": "Failed to generate API key", "details": e.response.text, "status_code": e.response.status_code}
        except httpx.RequestError as e:
            logger.error(f"Request error generating API key: {e}")
            return {"error": "Failed to connect to Convex", "details": str(e)}
        except Exception as e:
            logger.exception("Unexpected error generating API key")
            return {"error": "An unexpected error occurred", "details": str(e)}

async def list_active_keys() -> List[Dict[str, Any]]:
    """Calls the Convex HTTP endpoint to list all active API keys.

    Returns:
        A list of dictionaries, each representing an active API key, or an empty list if an error occurs.
    """
    if not CONVEX_HTTP_URL:
        logger.error("Cannot list keys: Convex HTTP URL not configured")
        return []

    url = f"{CONVEX_HTTP_URL}/api/keys"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, timeout=10.0)
            response.raise_for_status()
            keys = response.json()
            # Ensure we return a list, even if the endpoint returns something else unexpectedly
            return keys if isinstance(keys, list) else []
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error listing API keys: {e.response.status_code} - {e.response.text}")
            return []
        except httpx.RequestError as e:
            logger.error(f"Request error listing API keys: {e}")
            return []
        except Exception as e:
            logger.exception("Unexpected error listing API keys")
            return []

async def get_user_keys(user_id: str) -> List[Dict[str, Any]]:
    """Calls the Convex HTTP endpoint to get API keys for a specific user.

    Args:
        user_id: The ID of the user to get API keys for.

    Returns:
        A list of dictionaries, each representing an API key for this user, or an empty list if an error occurs.
    """
    if not CONVEX_HTTP_URL:
        logger.error("Cannot get user keys: Convex HTTP URL not configured")
        return []

    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/api-key"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, timeout=10.0)
            response.raise_for_status()
            keys = response.json()
            # Ensure we return a list, even if the endpoint returns something else unexpectedly
            return keys if isinstance(keys, list) else []
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error getting user API keys: {e.response.status_code} - {e.response.text}")
            return []
        except httpx.RequestError as e:
            logger.error(f"Request error getting user API keys: {e}")
            return []
        except Exception as e:
            logger.exception("Unexpected error getting user API keys")
            return []

async def revoke_api_key(key_id: str) -> Dict[str, Any]:
    """Calls the Convex HTTP endpoint to revoke an API key by its ID.

    Args:
        key_id: The ID of the API key to revoke (this is the Convex document ID, not the key itself).

    Returns:
        A dictionary indicating success or failure.
    """
    if not CONVEX_HTTP_URL:
        return {"error": "Convex HTTP URL not configured"}

    url = f"{CONVEX_HTTP_URL}/api/api-keys/{key_id}"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.delete(url, timeout=10.0)
            response.raise_for_status()
            # Check if response body is valid JSON, otherwise return generic success
            try:
                return response.json()
            except Exception:
                 return {"success": True, "message": "Revocation request sent successfully."}
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error revoking API key {key_id}: {e.response.status_code} - {e.response.text}")
            return {"error": "Failed to revoke API key", "details": e.response.text, "status_code": e.response.status_code}
        except httpx.RequestError as e:
            logger.error(f"Request error revoking API key {key_id}: {e}")
            return {"error": "Failed to connect to Convex", "details": str(e)}
        except Exception as e:
            logger.exception(f"Unexpected error revoking API key {key_id}")
            return {"error": "An unexpected error occurred", "details": str(e)}

# You might need a function to get the Convex URL dynamically or from config
def get_convex_http_url() -> Optional[str]:
    """Retrieves the Convex HTTP URL from environment variables."""
    return os.getenv("CONVEX_HTTP_URL")