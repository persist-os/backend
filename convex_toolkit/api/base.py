import os
from typing import Dict, Any, Optional
import requests
from agno.utils.log import logger
from config import CONVEX_HTTP_URL

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def call_convex_api(path: str, method: str = "GET", args: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    Generic function to call any Convex API endpoint.
    
    Args:
        path (str): The API endpoint path
        method (str): The HTTP method to use (GET, POST, PUT, DELETE)
        args (Dict[str, Any]): The arguments to send (as query params for GET, as JSON body for others)
    
    Returns:
        Dict[str, Any]: The JSON response from the API or an error dict
    """
    if not CONVEX_HTTP_URL:
        return {"error": "CONVEX_HTTP_URL environment variable not set"}
    
    if args is None:
        args = {}
        
    headers = {"accept": "application/json"}
    
    try:
        # Remove any leading slashes from the path
        path = path.lstrip('/')
        
        # Construct the full URL by joining the base URL and path
        full_url = f"{CONVEX_HTTP_URL.rstrip('/')}/{path}"
        
        logger.info(f"Calling Convex API at {full_url} with method {method}")
        
        if method.upper() == "GET":
            response = requests.get(full_url, headers=headers, params=args)
        else:
            response = requests.request(
                method=method.upper(),
                url=full_url,
                headers=headers,
                json=args
            )
        
        if response.status_code == 200:
            return response.json()
        else:
            error_msg = f"Request failed with status code {response.status_code}: {response.text}"
            logger.error(error_msg)
            return {"error": error_msg}
            
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(error_msg)
        return {"error": error_msg} 