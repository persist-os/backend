from typing import Dict, Any, Optional

from agno.tools import Toolkit
from .api import (
    get_creator_by_id,
    list_creators,
    get_creator_social_presence,
    search_creators,
    get_creator_analytics
)
from config import GROQ_API_KEY, CONVEX_HTTP_URL

class ConvexToolkit(Toolkit):
    def __init__(self):
        super().__init__(name="convex_toolkit")
        if not CONVEX_HTTP_URL:
            raise ValueError("CONVEX_HTTP_URL environment variable not set")
            
        # Register all the tool functions
        self.register(self.get_creator_by_id)
        self.register(self.list_creators)
        self.register(self.get_creator_social_presence)
        self.register(self.search_creators)
        self.register(self.get_creator_analytics)

    def get_creator_by_id(self, creator_id: str) -> Dict[str, Any]:
        """
        Get a single creator by ID, including their social accounts and API keys.
        
        Args:
            creator_id (str): The ID of the creator to fetch
            
        Returns:
            Dict[str, Any]: Creator data including social accounts and API keys
        """
        if not creator_id:
            return {"error": "creator_id is required"}
        return get_creator_by_id(creator_id)

    def list_creators(
        self,
        is_active: Optional[bool] = None,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        List all creators with optional filtering.
        
        Args:
            is_active (Optional[bool]): Filter by active status
            limit (Optional[int]): Maximum number of creators to return
            
        Returns:
            Dict[str, Any]: List of creators matching the criteria
        """
        if limit is not None and limit <= 0:
            return {"error": "limit must be a positive integer"}
        return list_creators(is_active=is_active, limit=limit)

    def get_creator_social_presence(self, creator_id: str) -> Dict[str, Any]:
        """
        Get creator's social media presence including recent content.
        
        Args:
            creator_id (str): The ID of the creator
            
        Returns:
            Dict[str, Any]: Social media accounts with recent content
        """
        if not creator_id:
            return {"error": "creator_id is required"}
        return get_creator_social_presence(creator_id)

    def search_creators(self, search_term: str) -> Dict[str, Any]:
        """
        Search creators by name.
        
        Args:
            search_term (str): The name to search for
            
        Returns:
            Dict[str, Any]: List of creators matching the search term
        """
        if not search_term:
            return {"error": "search_term is required"}
        return search_creators(search_term)

    def get_creator_analytics(
        self,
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
        if not creator_id:
            return {"error": "creator_id is required"}
        if start_time is not None and end_time is not None and start_time > end_time:
            return {"error": "start_time cannot be greater than end_time"}
        return get_creator_analytics(
            creator_id=creator_id,
            start_time=start_time,
            end_time=end_time
        )
