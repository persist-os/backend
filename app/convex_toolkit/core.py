from typing import Dict, Optional, Union
import json
from dataclasses import dataclass

from agno.tools import Toolkit
from .api import (
    save_instagram_token,
    get_instagram_token,
    save_youtube_token,
    get_youtube_token,
    users as convex_users
)
from .api.youtube_convex import store_video_analysis
from app.config import CONVEX_HTTP_URL
from .api.gmail_convex import save_gmail_token as save_gmail_token_api, get_gmail_token as get_gmail_token_api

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

        self.register(self.save_instagram_token)
        self.register(self.get_instagram_token)
        self.register(self.save_youtube_token)
        self.register(self.get_youtube_token)
        self.register(self.list_users)
        self.register(self.get_user_by_id)
        self.register(self.get_user_by_email)
        self.register(self.create_user)
        self.register(self.update_user)
        self.register(self.save_gmail_token)
        self.register(self.get_gmail_token)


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

    # --- User Management Functions ---
    def list_users(self) -> str:
        """
        List all users from the Convex backend.
        """
        response = convex_users.list_users()
        return self.process_response(response)

    def get_user_by_id(self, user_id: str) -> str:
        """
        Get a user by their ID from the Convex backend.
        """
        response = convex_users.get_user_by_id(user_id)
        return self.process_response(response)

    def get_user_by_email(self, email: str) -> str:
        """
        Get a user by their email from the Convex backend.
        """
        response = convex_users.get_user_by_email(email)
        return self.process_response(response)

    def create_user(self, name: str, email: str, image: Optional[str] = None, user_id: Optional[str] = None) -> str:
        """
        Create a new user in the Convex backend.
        """
        response = convex_users.create_user(name=name, email=email, image=image, user_id=user_id)
        return self.process_response(response)

    def update_user(self, user_id: str, name: Optional[str] = None, email: Optional[str] = None, image: Optional[str] = None) -> str:
        """
        Update a user's information in the Convex backend.
        """
        response = convex_users.update_user(user_id=user_id, name=name, email=email, image=image)
        return self.process_response(response)

    def store_video_analysis(self, user_id: str, video_id: str, analysis_data: dict) -> str:
        """
        Store YouTube video analysis data in Convex.
        """
        response = store_video_analysis(user_id=user_id, video_id=video_id, analysis_data=analysis_data)
        return self.process_response(response)

    def save_gmail_token(
        self,
        user_id: str,
        email: str,
        access_token: str,
        refresh_token: str,
    ) -> str:
        """
        Save Gmail OAuth tokens to Convex.
        Args:
            user_id (str): The user's ID in our system
            email (str): The user's Gmail address
            access_token (str): The OAuth access token
            refresh_token (str): The OAuth refresh token
        Returns:
            str: Response from Convex as a formatted string
        """
        response = save_gmail_token_api(
            user_id=user_id,
            email=email,
            access_token=access_token,
            refresh_token=refresh_token,
        )
        return self.process_response(response)

    def get_gmail_token(
        self,
        user_id: str,
    ) -> str:
        """
        Get Gmail OAuth tokens from Convex.
        Args:
            user_id (str): The user's ID in our system
        Returns:
            str: Response containing the tokens as a formatted string
        """
        response = get_gmail_token_api(
            user_id=user_id,
        )
        return self.process_response(response)
