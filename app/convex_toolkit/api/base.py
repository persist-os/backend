import os
import time
from typing import Dict, Any
import httpx
from agno.utils.log import logger
from app.config import CONVEX_HTTP_URL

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

async def call_convex_api(
    path: str,
    method: str = "GET",
    args: Dict[str, Any] = None,
    timeout: int = 30,
    max_retries: int = 3,
    retry_delay: int = 2
) -> Dict[str, Any]:
    """
    Performs an HTTP request to a Convex API endpoint with configurable retry logic and error handling.
    
    Attempts the request up to `max_retries` times for transient errors such as server errors or rate limiting. Treats both HTTP 200 (OK) and 201 (Created) responses as successful. Returns a structured response indicating success or failure, including error details if all attempts fail.
    
    Args:
        path: The API endpoint path, relative to the Convex base URL.
        method: The HTTP method to use (e.g., "GET", "POST", "PUT", "DELETE").
        args: Arguments to send with the request (as query parameters for GET, as JSON body for other methods).
        timeout: Request timeout in seconds.
        max_retries: Maximum number of retry attempts for transient errors.
        retry_delay: Delay between retries in seconds.
    
    Returns:
        A dictionary containing the API response data on success, or error information on failure.
    """

    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if args is None:
        args = {}
        
    headers = {"accept": "application/json"}
    
    # Remove any leading slashes from the path
    path = path.lstrip('/')
    
    # Construct the full URL by joining the base URL and path
    full_url = f"{CONVEX_HTTP_URL.rstrip('/')}/{path}"
    
    logger.info(f"Calling Convex API at {full_url} with method {method}")
    
    attempts = 0
    last_error = None
    
    while attempts < max_retries:
        attempts += 1
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                if method.upper() == "GET":
                    response = await client.get(
                        full_url,
                        headers=headers,
                        params=args
                    )
                else:
                    response = await client.request(
                        method=method.upper(),
                        url=full_url,
                        headers=headers,
                        json=args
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

        except httpx.TimeoutException:
            last_error = f"Request timed out after {timeout} seconds"
        except httpx.ConnectError:
            last_error = "Connection error, unable to reach the server"
        except Exception as e:
            last_error = f"Error calling Convex API: {str(e)}"

        # Log the retry attempt
        if attempts < max_retries:
            logger.warning(f"Attempt {attempts} failed: {last_error}. Retrying in {retry_delay} seconds...")
            time.sleep(retry_delay)
        else:
            logger.error(f"All {max_retries} attempts failed. Last error: {last_error}")

    # If we've exhausted all retries, return the error
    return format_api_response(False, error=last_error)