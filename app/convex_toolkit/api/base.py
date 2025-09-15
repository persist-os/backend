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


async def call_convex_api_custom_query(
    path: str,
    query_string: str,
    timeout: int = 30,
    max_retries: int = 3,
    retry_delay: int = 2
) -> Dict[str, Any]:
    """
    Call Convex API with a custom query string that supports multiple parameters with same name.
    
    Args:
        path (str): The API endpoint path
        query_string (str): The pre-built query string (without leading ?)
        timeout (int): Request timeout in seconds
        max_retries (int): Maximum number of retry attempts for transient errors
        retry_delay (int): Delay between retries in seconds
    
    Returns:
        Dict[str, Any]: The JSON response from the API or an error dict
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    headers = {"accept": "application/json"}
    
    # Remove any leading slashes from the path
    path = path.lstrip('/')
    
    # Construct the full URL with custom query string
    full_url = f"{CONVEX_HTTP_URL.rstrip('/')}/{path}?{query_string}"
    
    logger.info(f"Calling Convex API at {full_url} with custom query")
    
    attempts = 0
    last_error = None
    
    while attempts < max_retries:
        attempts += 1
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    full_url,
                    headers=headers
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