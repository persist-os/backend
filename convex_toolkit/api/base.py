import os
from typing import Dict, Any, Optional
import requests
from agno.utils.log import logger
from config import CONVEX_HTTP_URL

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def call_convex_api(path: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generic function to call any Convex API endpoint.
    
    Args:
        path (str): The API endpoint path
        args (Dict[str, Any]): The arguments to send to the endpoint
    
    Returns:
        Dict[str, Any]: The JSON response from the API or an error dict
    """
    if not CONVEX_HTTP_URL:
        return {"error": "CONVEX_HTTP_URL environment variable not set"}
        
    headers = {"accept": "application/json"}
    body = {
        "path": path,
        "args": args,
        "format": "json"
    }
    
    try:
        logger.info(f"Calling Convex API at {CONVEX_HTTP_URL} with path: {path}")
        response = requests.post(CONVEX_HTTP_URL, headers=headers, json=body)
        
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