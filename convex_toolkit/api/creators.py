from typing import Dict, Any, Optional
from .base import call_convex_api
import json

def get_creator_by_id(creator_id: str) -> Dict[str, Any]:
    """
    Get a single creator by ID, including their social accounts and API keys.
    
    Args:
        creator_id (str): The ID of the creator to fetch
        
    Returns:
        Dict[str, Any]: Creator data including social accounts and API keys
    """
    print(f"\n=== Calling get_creator_by_id ===")
    print(f"Path: creator/{creator_id}")
    print(f"Arguments: {{}}")
    
    response = call_convex_api(
        path=f"creator/{creator_id}",
        args={}
    )
    print(f"Response: {json.dumps(response, indent=2)}\n")
    return response

def list_creators(is_active: Optional[bool] = None, limit: Optional[int] = None) -> Dict[str, Any]:
    """
    List all creators with optional filtering.
    
    Args:
        is_active (Optional[bool]): Filter by active status
        limit (Optional[int]): Maximum number of creators to return
        
    Returns:
        Dict[str, Any]: List of creators matching the criteria
    """
    args = {}
    if is_active is not None:
        args["isActive"] = is_active
    if limit is not None:
        args["limit"] = limit
    
    print(f"\n=== Calling list_creators ===")
    print(f"Path: listCreators")
    print(f"Arguments: {json.dumps(args, indent=2)}")
    
    response = call_convex_api(
        path="listCreators",
        args=args
    )
    print(f"Response: {json.dumps(response, indent=2)}\n")
    return response

def get_creator_social_presence(creator_id: str) -> Dict[str, Any]:
    """
    Get creator's social media presence including recent content.
    
    Args:
        creator_id (str): The ID of the creator
        
    Returns:
        Dict[str, Any]: Social media accounts with recent content
    """
    print(f"\n=== Calling get_creator_social_presence ===")
    print(f"Path: creator/{creator_id}/social")
    print(f"Arguments: {{}}")
    
    response = call_convex_api(
        path=f"creator/{creator_id}/social",
        args={}
    )
    print(f"Response: {json.dumps(response, indent=2)}\n")
    return response

def search_creators(search_term: str) -> Dict[str, Any]:
    """
    Search creators by name.
    
    Args:
        search_term (str): The name to search for
        
    Returns:
        Dict[str, Any]: List of creators matching the search term
    """
    print(f"\n=== Calling search_creators ===")
    print(f"Path: creators/search")
    print(f"Arguments: {json.dumps({'searchTerm': search_term}, indent=2)}")
    
    response = call_convex_api(
        path="creators/search",
        args={"searchTerm": search_term}
    )
    print(f"Response: {json.dumps(response, indent=2)}\n")
    return response

def get_creator_analytics(
    creator_id: str,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None
) -> Dict[str, Any]:
    """
    Get creator's content analytics.
    
    Args:
        creator_id (str): The ID of the creator
        start_time (Optional[int]): Start timestamp for analytics
        end_time (Optional[int]): End timestamp for analytics
        
    Returns:
        Dict[str, Any]: Analytics data for the creator
    """
    args = {}
    if start_time is not None:
        args["startTime"] = start_time
    if end_time is not None:
        args["endTime"] = end_time
    
    print(f"\n=== Calling get_creator_analytics ===")
    print(f"Path: creator/{creator_id}/analytics")
    print(f"Arguments: {json.dumps(args, indent=2)}")
    
    response = call_convex_api(
        path=f"creator/{creator_id}/analytics",
        args=args
    )
    print(f"Response: {json.dumps(response, indent=2)}\n")
    return response 