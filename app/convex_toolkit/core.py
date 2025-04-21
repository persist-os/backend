from typing import Dict, Optional, Union
import json
from dataclasses import dataclass

from agno.tools import Toolkit
from .api import (
    get_creator_by_id,
    list_creators,
    get_creator_social_presence,
    search_creators,
    get_creator_analytics,
    save_instagram_token,
    get_instagram_token,
    save_youtube_token,
    get_youtube_token
)
from app.config import CONVEX_HTTP_URL

@dataclass
class ConvexResponse:
    success: bool
    data: Optional[Union[Dict, list]] = None
    error: Optional[str] = None
    message: Optional[str] = None

    def to_agent_string(self) -> str:
        """Convert the response to a clean string format for the agent"""
        if not self.success:
            return f"Error: {self.error or self.message or 'Unknown error'}"
        
        if self.data is None:
            return "No data available"
            
        try:
            if isinstance(self.data, (dict, list)):
                # Mask sensitive fields instead of removing them
                if isinstance(self.data, dict):
                    data_copy = self.data.copy()
                    for sensitive_key in ['apiKey', 'apiKeys']:
                        if sensitive_key in data_copy:
                            if isinstance(data_copy[sensitive_key], list):
                                # Mask each API key in the list
                                data_copy[sensitive_key] = [
                                    {**key, 'key': '[MASKED]'} if isinstance(key, dict) else '[MASKED]'
                                    for key in data_copy[sensitive_key]
                                ]
                            else:
                                data_copy[sensitive_key] = '[MASKED]'
                else:
                    data_copy = self.data
                
                return json.dumps(data_copy, indent=2, ensure_ascii=False)
            return str(self.data)
        except Exception as e:
            return f"Error formatting data: {str(e)}"

class ResponseHandler:
    @staticmethod
    def parse_response(response: Union[str, Dict]) -> ConvexResponse:
        """
        Parse and validate API response.
        
        Args:
            response: Raw response from API (either string or dict)
            
        Returns:
            ConvexResponse: Parsed and validated response object
        """
        # Handle None response
        if response is None:
            return ConvexResponse(
                success=False,
                error="No response received",
                message="API returned no response"
            )
            
        # Convert string response to dict if needed
        if isinstance(response, str):
            try:
                response = json.loads(response)
            except json.JSONDecodeError:
                return ConvexResponse(
                    success=False,
                    error="Invalid JSON response",
                    message="Failed to parse response as JSON"
                )
        
        # Validate response structure
        if not isinstance(response, dict):
            return ConvexResponse(
                success=False,
                error="Invalid response format",
                message=f"Response must be a dictionary, got {type(response)}"
            )
            
        success = response.get("success", False)
        data = response.get("data")
        message = response.get("message", "Unknown error occurred")
        
        if not success or data is None:
            return ConvexResponse(
                success=False,
                error=message,
                message=message
            )
            
        return ConvexResponse(
            success=True,
            data=data,
            message=message
        )
    
    @staticmethod
    def format_for_agent(response: ConvexResponse) -> str:
        """
        Format response for agent consumption.
        
        Args:
            response: Parsed ConvexResponse object
            
        Returns:
            str: Formatted string safe for agent consumption
        """
        return response.to_agent_string()

class ConvexToolkit(Toolkit):
    def __init__(self):
        super().__init__(name="convex_toolkit")
        if not CONVEX_HTTP_URL:
            raise ValueError("CONVEX_HTTP_URL environment variable not set")
            
        self.response_handler = ResponseHandler()
        
        # Register all the tool functions
        self.register(self.get_creator_by_id)
        self.register(self.list_creators)
        self.register(self.get_creator_social_presence)
        self.register(self.search_creators)
        self.register(self.get_creator_analytics)
        self.register(self.save_instagram_token)
        self.register(self.get_instagram_token)
        self.register(self.save_youtube_token)
        self.register(self.get_youtube_token)

    def process_response(self, response: Union[str, Dict]) -> str:
        parsed = self.response_handler.parse_response(response)
        return parsed.to_agent_string()

    def save_instagram_token(
        self,
        user_id: str,
        instagram_id: str,
        username: str,
        access_token: str,
        refresh_token: str,
    ) -> str:
        response = save_instagram_token(
            user_id=user_id,
            instagram_id=instagram_id,
            username=username,
            access_token=access_token,
            refresh_token=refresh_token,
        )
        return self.process_response(response)

    def get_instagram_token(
        self,
        user_id: str,
    ) -> str:
        response = get_instagram_token(
            user_id=user_id,
        )
        return self.process_response(response)

    def get_creator_by_id(self, user_id: str) -> str:
        """
        Get a single creator by ID, including their social accounts and API keys.
        
        Args:
            user_id (str): The ID of the creator to fetch
            
        Returns:
            str: Creator data as a formatted string
        """
        if not user_id:
            return "Error: user_id is required"
            
        response = get_creator_by_id(user_id)
        return self.process_response(response)

    def list_creators(
        self,
        is_active: Optional[bool] = None,
        limit: Optional[int] = None
    ) -> str:
        """
        List all creators with optional filtering.
        
        Args:
            is_active (Optional[bool]): Filter by active status
            limit (Optional[int]): Maximum number of creators to return
            
        Returns:
            str: List of creators as a formatted string
        """
        if limit is not None and limit <= 0:
            return "Error: limit must be a positive integer"
            
        response = list_creators(is_active=is_active, limit=limit)
        return self.process_response(response)

    def get_creator_social_presence(self, user_id: str) -> str:
        """
        Get creator's social media presence including recent content.
        
        Args:
            user_id (str): The ID of the creator
            
        Returns:
            str: Social media data as a formatted string
        """
        if not user_id:
            return "Error: user_id is required"
            
        response = get_creator_social_presence(user_id)
        return self.process_response(response)

    def search_creators(self, search_term: str) -> str:
        """
        Search creators by name.
        
        Args:
            search_term (str): The name to search for
            
        Returns:
            str: Search results as a formatted string
        """
        if not search_term:
            return "Error: search_term is required"
            
        response = search_creators(search_term)
        return self.process_response(response)

    def get_creator_analytics(
        self,
        user_id: str,
        start_time: Optional[int] = None,
        end_time: Optional[int] = None
    ) -> str:
        """
        Get creator's content analytics.
        
        Args:
            user_id (str): The ID of the creator
            start_time (Optional[int]): Start timestamp for analytics
            end_time (Optional[int]): End timestamp for analytics
            
        Returns:
            str: Analytics data as a formatted string
        """
        if not user_id:
            return "Error: user_id is required"
        if start_time is not None and end_time is not None and start_time > end_time:
            return "Error: start_time cannot be greater than end_time"
            
        response = get_creator_analytics(
            user_id=user_id,
            start_time=start_time,
            end_time=end_time
        )
        return self.process_response(response)

    def save_youtube_token(
        self,
        user_id: str,
        youtube_id: str,
        username: str,
        access_token: str,
        refresh_token: str,
    ) -> str:
        """
        Save YouTube OAuth tokens to Convex.
        
        Args:
            user_id (str): The user's ID in our system
            youtube_id (str): The YouTube channel ID
            username (str): The YouTube channel name
            access_token (str): The OAuth access token
            refresh_token (str): The OAuth refresh token
            
        Returns:
            str: Response from Convex as a formatted string
        """
        response = save_youtube_token(
            user_id=user_id,
            youtube_id=youtube_id,
            username=username,
            access_token=access_token,
            refresh_token=refresh_token,
        )
        return self.process_response(response)

    def get_youtube_token(
        self,
        user_id: str,
    ) -> str:
        """
        Get YouTube OAuth tokens from Convex.
        
        Args:
            user_id (str): The user's ID in our system
            
        Returns:
            str: Response containing the tokens as a formatted string
        """
        response = get_youtube_token(
            user_id=user_id,
        )
        return self.process_response(response)
