"""
Functions for interacting with Convex HTTP action endpoints related to API keys.

This module provides asynchronous functions to:
- Insert a new API key hash associated with a user ID via a specific HTTP action endpoint.
- Validate an API key hash and retrieve the associated user ID using a specific HTTP action endpoint.
- Retrieve all API keys for a specific user.
- Delete an API key.

It relies on configuration values (CONVEX_HTTP_URL)
loaded via the app.config module and uses httpx for making asynchronous HTTP requests.
"""
import httpx
import os
import json
from typing import Optional, List, Dict, Any, Union, Tuple
from dotenv import load_dotenv
from fastapi import HTTPException
from app.config import CONVEX_HTTP_URL
import logging
import socket

load_dotenv()
logger = logging.getLogger(__name__)

# --- Constants ---
CONVEX_API_KEY_INSERT_ENDPOINT = "/api/api-keys"
CONVEX_API_KEY_VALIDATE_ENDPOINT = "/api/api-keys/validate"
CONVEX_API_KEY_USER_KEYS_ENDPOINT = "/api/api-keys/user" 
CONVEX_API_KEY_DELETE_ENDPOINT = "/api/api-keys/delete"
DEFAULT_TIMEOUT = 30.0  # Default timeout for HTTP requests in second

async def insert_api_key(user_id: str, key_hash: str, key_id: Optional[str] = None, 
                         scopes: Optional[List[str]] = None, rate_tier: Optional[str] = None, 
                         client_type: str = "web") -> None:
    """
    Calls the Convex HTTP action endpoint to store a new API key hash.

    Uses the 'POST /api/api-keys' endpoint.

    Args:
        user_id: The ID of the user associated with the API key.
        key_hash: The hashed version of the API key to store.
        key_id: Optional unique identifier for the key.
        scopes: Optional list of permission scopes.
        rate_tier: Optional rate limiting tier.

    Raises:
        HTTPException: 
            - 500: If the Convex URL is not configured.
            - 503: If unable to connect to Convex.
            - 504: If the request to Convex times out.
            - Specific status code from Convex: If the Convex endpoint returns an error status.
            - 500: For any other unexpected errors during the process.
    """
    if not CONVEX_HTTP_URL:
        logger.error("Convex URL not configured for API key insertion.")
        raise HTTPException(status_code=500, detail="Internal configuration error: Convex URL not set.")

    url = f"{CONVEX_HTTP_URL}{CONVEX_API_KEY_INSERT_ENDPOINT}"
    headers = {"Content-Type": "application/json"}

    # Create payload with all available parameters
    payload = {"user_id": user_id, "key_hash": key_hash, "clientType": client_type}
    
    # Add optional parameters if provided
    if key_id:
        payload["key_id"] = key_id
    if scopes:
        payload["scopes"] = scopes
    if rate_tier:
        payload["rate_tier"] = rate_tier

    try:
        logger.info(f"[APIKEY] Attempting to POST to Convex: url={url}, payload={payload}")
        try:
            convex_host = url.split('/')[2]
            convex_ip = socket.gethostbyname(convex_host)
            logger.info(f"[APIKEY] Convex host {convex_host} resolves to {convex_ip}")
        except Exception as dns_exc:
            logger.warning(f"[APIKEY] Could not resolve Convex host: {dns_exc}")
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload
            )
            response.raise_for_status()

            if response.status_code == 201:
                logger.info(f"Successfully inserted API key for user {user_id}.")
            else:
                # Log unexpected success codes, but don't raise an error
                logger.warning(f"Convex insert API key route for user {user_id} returned unexpected status: {response.status_code}")

    except httpx.TimeoutException as timeout_exc:
        logger.error(f"[APIKEY] Timeout calling Convex route {CONVEX_API_KEY_INSERT_ENDPOINT} for user {user_id}. Possible VPC/NAT/firewall issue. Exception: {timeout_exc}")
        raise HTTPException(status_code=504, detail="Request to Convex timed out.")
    except httpx.HTTPStatusError as exc:
        status_code = 500
        detail = "Failed to store API key via Convex."
        if exc.response:
            status_code = exc.response.status_code
            detail = f"Failed to store API key via Convex: {status_code}"
            try:
                # Attempt to parse specific error from Convex response
                error_data = exc.response.json()
                if isinstance(error_data, dict) and "error" in error_data:
                    detail = f"Failed to store API key: {error_data['error']}"
            except json.JSONDecodeError:
                logger.warning(f"Could not parse JSON error response from Convex for user {user_id}. Body: {exc.response.text[:100]}...")
            except Exception as parse_err:
                logger.warning(f"Error parsing Convex error response for user {user_id}: {parse_err}")

        logger.error(f"HTTP error calling Convex route {CONVEX_API_KEY_INSERT_ENDPOINT} for user {user_id}: {status_code} - Response: {exc.response.text if exc.response else 'N/A'}")
        raise HTTPException(status_code=status_code, detail=detail)
    except httpx.RequestError as exc:
        logger.error(f"[APIKEY] Request error calling Convex route {CONVEX_API_KEY_INSERT_ENDPOINT} for user {user_id}: {exc}. This may indicate a VPC, NAT, or firewall misconfiguration. Exception type: {type(exc)}")
        raise HTTPException(status_code=503, detail=f"Unable to connect to Convex: {exc}")
    except Exception as e:
        logger.exception(f"Unexpected error calling Convex route {CONVEX_API_KEY_INSERT_ENDPOINT} for user {user_id}") # Use logger.exception to include stack trace
        raise HTTPException(status_code=500, detail="An unexpected error occurred while storing the API key.")


async def validate_api_key(key_hash: str) -> Optional[str]:
    """
    Calls the Convex HTTP action endpoint to validate an API key hash and return the associated user ID.

    Uses the 'POST /api/api-keys/validate' endpoint. This function handles expected
    errors (like invalid keys, timeouts, or connection issues) internally by logging
    them and returning None. It does not raise HTTPException itself.

    Args:
        key_hash: The hashed API key to validate.

    Returns:
        The user_id associated with the key hash if the key is valid and the request succeeds.
        Returns None if:
            - The Convex URL is not configured.
            - The API key is invalid (endpoint returns 401).
            - The request to Convex times out.
            - There is a connection error to Convex.
            - The response from Convex cannot be parsed.
            - Any other unexpected error occurs during the validation process.
    """
    if not CONVEX_HTTP_URL:
        logger.error("Convex URL not configured for API key validation.")
        return None

    url = f"{CONVEX_HTTP_URL}{CONVEX_API_KEY_VALIDATE_ENDPOINT}"
    headers = {"Content-Type": "application/json"}

    payload = {"key_hash": key_hash}

    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload
            )

            # Check specifically for 200 OK which indicates successful validation
            if response.status_code == 200:
                result = response.json()
                user_id = result.get("userId")
                if result.get("success") and user_id:
                    logger.info(f"Convex validation successful for key hash.")
                    return user_id
                else:
                    # Should not happen with 200 OK and the expected route logic, but handle defensively
                    logger.warning(f"Convex validation endpoint returned 200 OK but payload unexpected: {result}")
                    return None
            # Check for 401 Unauthorized which indicates an invalid key
            elif response.status_code == 401:
                logger.info(f"Convex validation returned 401 for key hash (key invalid).")
                # Optionally parse error message if needed: error_details = response.json().get("error")
                return None
            else:
                # Handle other non-200/401 status codes as errors
                response.raise_for_status() # Raise HTTPStatusError for other client/server errors
                # If raise_for_status doesn't throw (e.g., 3xx redirect), treat as failure
                logger.warning(f"Convex validation endpoint returned unexpected non-error status: {response.status_code}")
                return None

    except httpx.TimeoutException:
        logger.error(f"Timeout calling Convex validation endpoint {CONVEX_API_KEY_VALIDATE_ENDPOINT}")
        return None # Treat timeout as validation failure
    except httpx.HTTPStatusError as exc:
        # Log errors for non-200/401 responses that raise_for_status caught
        status_code_str = str(exc.response.status_code) if exc.response else "N/A"
        response_text = exc.response.text[:200] if exc.response else "N/A" # Limit response text length
        logger.error(f"HTTP error calling Convex validation endpoint {CONVEX_API_KEY_VALIDATE_ENDPOINT}: {status_code_str} - Response: {response_text}...")
        return None # Treat HTTP error as validation failure
    except httpx.RequestError as exc:
        logger.error(f"Request error calling Convex validation endpoint {CONVEX_API_KEY_VALIDATE_ENDPOINT}: {exc}")
        return None # Treat request error as validation failure
    except json.JSONDecodeError:
        logger.error(f"Failed to decode JSON response from Convex validation endpoint {CONVEX_API_KEY_VALIDATE_ENDPOINT}")
        return None
    except Exception as e:
        logger.exception(f"Unexpected error calling Convex validation endpoint {CONVEX_API_KEY_VALIDATE_ENDPOINT}") # Log full stack trace
        return None # Treat unexpected errors as validation failure


async def get_user_api_keys(user_id: str) -> Optional[List[Dict[str, Any]]]:
    """
    Retrieves all API keys for a specific user from Convex.

    Uses the 'GET /api/api-keys/user/{user_id}' endpoint.

    Args:
        user_id: The ID of the user to retrieve API keys for.

    Returns:
        A list of API key objects if successful, None if there was an error.
        Each key object contains:
            - key_id: The unique identifier for the key
            - created_at: Timestamp when the key was created
            - scopes: List of permission scopes
            - rate_tier: Rate limiting tier
        
        Note: The hashed key is not returned for security reasons.
    """
    if not CONVEX_HTTP_URL:
        logger.error("Convex URL not configured for fetching user API keys.")
        return None

    url = f"{CONVEX_HTTP_URL}{CONVEX_API_KEY_USER_KEYS_ENDPOINT}/{user_id}"
    headers = {"Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.get(
                url,
                headers=headers
            )
            response.raise_for_status()

            if response.status_code == 200:
                result = response.json()
                if result.get("success") and "keys" in result:
                    logger.info(f"Successfully retrieved API keys for user {user_id}")
                    return result["keys"]
                else:
                    logger.warning(f"Unexpected response format from Convex when fetching API keys for user {user_id}")
                    return []
            else:
                logger.warning(f"Unexpected status code {response.status_code} when fetching API keys for user {user_id}")
                return []

    except httpx.TimeoutException:
        logger.error(f"Timeout calling Convex to fetch API keys for user {user_id}")
        return None
    except httpx.HTTPStatusError as exc:
        status_code_str = str(exc.response.status_code) if exc.response else "N/A"
        response_text = exc.response.text[:200] if exc.response else "N/A"
        logger.error(f"HTTP error fetching API keys for user {user_id}: {status_code_str} - Response: {response_text}...")
        return None
    except httpx.RequestError as exc:
        logger.error(f"Request error fetching API keys for user {user_id}: {exc}")
        return None
    except json.JSONDecodeError:
        logger.error(f"Failed to decode JSON response when fetching API keys for user {user_id}")
        return None
    except Exception as e:
        logger.exception(f"Unexpected error fetching API keys for user {user_id}")
        return None


async def delete_api_key(key_id: str, user_id: Optional[str] = None) -> bool:
    """
    Deletes an API key from Convex.

    Uses the 'DELETE /api/api-keys/delete' endpoint.

    Args:
        key_id: The unique identifier of the API key to delete.
        user_id: Optional user ID to verify ownership of the key.

    Returns:
        True if the key was successfully deleted, False otherwise.
    """
    if not CONVEX_HTTP_URL:
        logger.error("Convex URL not configured for deleting API key.")
        return False

    url = f"{CONVEX_HTTP_URL}{CONVEX_API_KEY_DELETE_ENDPOINT}"
    headers = {"Content-Type": "application/json"}

    # Create payload with required key_id
    payload = {"key_id": key_id}
    
    # Add optional user_id if provided for ownership verification
    if user_id:
        payload["user_id"] = user_id

    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.delete(
                url,
                headers=headers,
                json=payload
            )
            response.raise_for_status()

            if response.status_code == 200:
                result = response.json()
                if result.get("success"):
                    logger.info(f"Successfully deleted API key {key_id}")
                    return True
                else:
                    error_message = result.get("error", "Unknown error")
                    logger.warning(f"Failed to delete API key {key_id}: {error_message}")
                    return False
            else:
                logger.warning(f"Unexpected status code {response.status_code} when deleting API key {key_id}")
                return False

    except httpx.TimeoutException:
        logger.error(f"Timeout calling Convex to delete API key {key_id}")
        return False
    except httpx.HTTPStatusError as exc:
        status_code_str = str(exc.response.status_code) if exc.response else "N/A"
        response_text = exc.response.text[:200] if exc.response else "N/A"
        logger.error(f"HTTP error deleting API key {key_id}: {status_code_str} - Response: {response_text}...")
        return False
    except httpx.RequestError as exc:
        logger.error(f"Request error deleting API key {key_id}: {exc}")
        return False
    except json.JSONDecodeError:
        logger.error(f"Failed to decode JSON response when deleting API key {key_id}")
        return False
    except Exception as e:
        logger.exception(f"Unexpected error deleting API key {key_id}")
        return False 