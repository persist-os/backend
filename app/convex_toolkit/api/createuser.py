from typing import Dict, Any, Optional
from .base import call_convex_api
import json

def create_creator(
    name: str,
    email: str,
    api_key: str,
    bio: Optional[str] = None,
    avatar: Optional[str] = None,
    is_active: Optional[bool] = True,
    metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create a new creator in the system.
    
    Args:
        name (str): The creator's full name
        email (str): The creator's email address
        api_key (str): The creator's API key
        bio (Optional[str]): The creator's biography
        avatar (Optional[str]): URL to the creator's avatar image
        is_active (Optional[bool]): Whether the creator is active
        metadata (Optional[Dict[str, Any]]): Additional metadata for the creator
        
    Returns:
        Dict[str, Any]: Response containing the created creator's ID
    """
    # Prepare the request body
    request_data = {
        "name": name,
        "email": email,
        "apiKey": api_key,
        "bio": bio,
        "avatar": avatar,
        "isActive": is_active,
        "metadata": metadata,
        "username": name.split(" ")[0]  # Using first name as username as per Convex implementation
    }
    
    # Remove None values to keep the request clean
    request_data = {k: v for k, v in request_data.items() if v is not None}
    
    print(f"\n=== Calling create_creator ===")
    print(f"Path: api/creators")
    print(f"Request Body: {json.dumps(request_data, indent=2)}")
    
    response = call_convex_api(
        path="api/creators",
        method="POST",
        args=request_data
    )
    print(f"Response: {json.dumps(response, indent=2)}\n")
    return response 