import os
import time
import asyncio
import random
import json
from typing import Dict, Any, Union, List
import httpx
from agno.utils.log import logger
from app.config import CONVEX_HTTP_URL
from app.utility.async_resource_manager import managed_http_client, TimeoutManager
from app.services.safeguard_service import get_safeguard_service

def format_api_response(success: bool, data: Any = None, error: str = None) -> Dict[str, Any]:
    """
    Format API response in a consistent way that's safe for the agent to process.
    
    Args:
        success (bool): Whether the API call was successful
        data (Any): The data to return if successful
        error (str): The error message if unsuccessful
        
    Returns:
        Dict[str, Any]: A properly formatted response
    """
    if success:
        return {
            "success": True,
            "data": data,
            "message": "Successfully retrieved data"
        }
    else:
        return {
            "success": False,
            "data": None,
            "message": f"Error: {error}"
        }


def serialize_for_json(obj: Any) -> Any:
    """
    Recursively serialize objects for JSON encoding.
    
    Auto-serializes Pydantic models using .model_dump() or .dict().
    Handles nested dicts, lists, and other JSON-serializable types.
    
    Args:
        obj: Object to serialize (can be Pydantic model, dict, list, or primitive)
        
    Returns:
        JSON-serializable object (dict, list, or primitive)
    """
    # Handle Pydantic models (v2 and v1)
    if hasattr(obj, 'model_dump'):
        # Pydantic v2
        try:
            return obj.model_dump()
        except Exception:
            try:
                return obj.dict()  # Fallback to v1
            except Exception:
                return str(obj)
    elif hasattr(obj, 'dict') and not isinstance(obj, dict):
        # Pydantic v1 (has dict() method but not a dict)
        try:
            return obj.dict()
        except Exception:
            return str(obj)
    
    # Handle dicts - recursively serialize values
    elif isinstance(obj, dict):
        return {key: serialize_for_json(value) for key, value in obj.items()}
    
    # Handle lists - recursively serialize items
    elif isinstance(obj, list):
        return [serialize_for_json(item) for item in obj]
    
    # Handle tuples - convert to list and serialize
    elif isinstance(obj, tuple):
        return [serialize_for_json(item) for item in obj]
    
    # Handle primitives (str, int, float, bool, None) - already JSON-serializable
    elif isinstance(obj, (str, int, float, bool, type(None))):
        return obj
    
    # Fallback: convert to string for unknown types
    else:
        try:
            # Try JSON serialization first (might work for some types)
            json.dumps(obj)
            return obj
        except (TypeError, ValueError):
            # If JSON serialization fails, convert to string
            return str(obj)

async def call_convex_api(
    path: str,
    method: str = "GET",
    args: Dict[str, Any] = None,
    timeout: int = 60,
    max_retries: int = 3,
    retry_delay: int = 1
) -> Dict[str, Any]:
    """
    Generic function to call any Convex API endpoint with retry logic.
    
    Args:
        path (str): The API endpoint path
        method (str): The HTTP method to use (GET, POST, PUT, DELETE)
        args (Dict[str, Any]): The arguments to send (as query params for GET, as JSON body for others)
        timeout (int): Request timeout in seconds
        max_retries (int): Maximum number of retry attempts for transient errors
        retry_delay (int): Delay between retries in seconds
    
    Returns:
        Dict[str, Any]: The JSON response from the API or an error dict
    """

    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if args is None:
        args = {}
    
    # CRITICAL: Auto-serialize Pydantic models and other non-serializable objects
    # This prevents "Object of type X is not JSON serializable" errors
    try:
        serialized_args = serialize_for_json(args)
    except Exception as e:
        logger.error(f"Failed to serialize args for Convex API call: {e}")
        # Fallback: try to convert to string representation
        serialized_args = {k: str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v for k, v in args.items()}
        
    headers = {"accept": "application/json"}
    
    # Remove any leading slashes from the path
    path = path.lstrip('/')
    
    # Construct the full URL by joining the base URL and path
    full_url = f"{CONVEX_HTTP_URL.rstrip('/')}/{path}"
    
    logger.info(f"Calling Convex API at {full_url} with method {method}")
    
    # Use USS for retry logic (migrated from manual retry loop)
    # Note: Retry-After header handling preserved via custom wrapper
    safeguard_service = await get_safeguard_service()
    
    last_error = None
    last_retry_after = None  # Track Retry-After header for 429 responses
    
    async def make_request_with_retry():
        """Execute Convex API request - raises exception on retryable errors."""
        nonlocal last_error, last_retry_after
        
        try:
            # Use managed HTTP client with connection pooling
            async with managed_http_client("convex_api", timeout=timeout) as client:
                # Wrap the request in timeout management
                async def make_request():
                    if method.upper() == "GET":
                        return await client.get(
                            full_url,
                            headers=headers,
                            params=serialized_args
                        )
                    else:
                        return await client.request(
                            method=method.upper(),
                            url=full_url,
                            headers=headers,
                            json=serialized_args
                        )
                
                response = await TimeoutManager.with_timeout(
                    make_request(),
                    timeout,
                    f"Convex API {method} {path}"
                )

            # Treat 200 OK and 201 Created as success
            if response.status_code == 200 or response.status_code == 201:
                return format_api_response(True, data=response.json())

            # Don't retry for client errors (4xx) except 429 (rate limiting)
            if 400 <= response.status_code < 500 and response.status_code != 429:
                error_msg = f"Request failed with status code {response.status_code}: {response.text}"
                logger.error(error_msg)
                return format_api_response(False, error=error_msg)

            # For 5xx server errors and 429 rate limiting, retry
            last_error = f"Request failed with status code {response.status_code}: {response.text}"

            # If 429, honor Retry-After header when present (preserve existing behavior)
            if response.status_code == 429:
                try:
                    header_val = response.headers.get("Retry-After")
                    if header_val:
                        last_retry_after = float(header_val)
                except Exception:
                    last_retry_after = None
            
            # Raise exception to trigger retry (with Retry-After info)
            raise ValueError(f"Retryable error: {last_error}")

        except asyncio.CancelledError:
            last_error = "Request was cancelled (likely due to client disconnect or resource cleanup)"
            logger.warning(f"Convex API request cancelled: {method} {path}")
            # Don't retry on cancellation - re-raise
            raise
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                last_error = "Event loop is closed - cannot retry"
                logger.warning(f"Convex API request failed due to closed event loop: {method} {path}")
                # Don't retry on closed event loop - re-raise
                raise
            else:
                last_error = f"Runtime error calling Convex API: {str(e)}"
                raise
        except (asyncio.TimeoutError, httpx.TimeoutException) as e:
            last_error = f"Request timed out after {timeout} seconds"
            raise
        except httpx.ConnectError as e:
            last_error = "Connection error, unable to reach the server"
            raise
        except Exception as e:
            if not last_error:
                last_error = f"Error calling Convex API: {str(e)}"
            raise

    # Use USS retry with custom delay for Retry-After (preserve existing behavior)
    attempts = 0
    while attempts < max_retries + 1:
        attempts += 1
        try:
            result = await make_request_with_retry()
            return result
        except (asyncio.CancelledError, RuntimeError) as e:
            # Don't retry on cancellation or closed event loop
            logger.error(f"Non-retryable error: {last_error or str(e)}")
            return format_api_response(False, error=last_error or str(e))
        except Exception as e:
            if attempts <= max_retries:
                # Calculate delay: prefer Retry-After if available, otherwise exponential backoff
                if last_retry_after is not None:
                    sleep_seconds = last_retry_after
                    last_retry_after = None  # Reset after using
                else:
                    # Use USS retry delay calculation (exponential backoff with jitter)
                    base = retry_delay
                    backoff = min(base * (2 ** (attempts - 1)), 10.0)
                    jitter_val = random.uniform(0, backoff)
                    sleep_seconds = backoff + jitter_val

            logger.warning(f"Attempt {attempts} failed: {last_error}. Retrying in {sleep_seconds:.2f} seconds...")
            await asyncio.sleep(sleep_seconds)
        else:
                logger.error(f"All {max_retries} attempts failed. Last error: {last_error or str(e)}")
                return format_api_response(False, error=last_error or str(e))

    # Should not reach here, but return error if we do
    return format_api_response(False, error=last_error or "Unknown error")