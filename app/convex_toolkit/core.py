from typing import Dict, Optional, Union, Any
import json
import logging
from dataclasses import dataclass

from agno.tools import Toolkit

logger = logging.getLogger(__name__)
from .api import (
    create_user,
    update_user,
    get_user_by_id,
    get_user_by_email,
    list_users,
)
from app.config import CONVEX_HTTP_URL
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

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
                    for sensitive_key in ['apiKey', 'apiKeys', 'password', 'token', 'secret']:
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
        Parse and validate API response using the centralized unwrapper.
        
        This method handles ALL inconsistent response formats by using the
        centralized unwrap_convex_response handler, then converting to the
        ConvexResponse format expected by the agent toolkit.
        
        Args:
            response: Raw response from API (any format)
            
        Returns:
            ConvexResponse: Parsed and validated response object
        """
        try:
            # Use the centralized unwrapper to handle all response formats
            unwrapped = unwrap_convex_response(response, context="core_response_handler")
            
            # Convert to ConvexResponse format expected by agent toolkit
            return ConvexResponse(
                success=unwrapped.success,
                data=unwrapped.data,
                error=unwrapped.error,
                message=unwrapped.message
            )
            
        except Exception as e:
            # Fallback for any unexpected errors
            return ConvexResponse(
                success=False,
                error=f"Response parsing failed: {str(e)}",
                message="Failed to parse API response"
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

# Global response handler instance for application use
response_handler = ResponseHandler()

def normalize_convex_response(response: Union[str, Dict, Any]) -> Dict[str, Any]:
    """
    Normalize any Convex response to a consistent dictionary format.
    
    This function handles ALL response formats from http.ts:
    - Simple data: { user: {...} }
    - Success format: { success: true, data: {...} }
    - Error format: { success: false, error: "..." }
    - Raw data: {...}
    
    Args:
        response: Raw response from any Convex API function
        
    Returns:
        Dict[str, Any]: Normalized response with 'success', 'data', 'error', 'message' keys
    """
    try:
        # Use the centralized unwrapper to handle all response formats
        unwrapped = unwrap_convex_response(response, context="normalize_convex_response")
        
        # Convert to dict format that application code expects
        return {
            "success": unwrapped.success,
            "data": unwrapped.data,
            "error": unwrapped.error,
            "message": unwrapped.message
        }
        
    except Exception as e:
        # Fallback for any unexpected errors
        return {
            "success": False,
            "data": None,
            "error": f"Response normalization failed: {str(e)}",
            "message": "Failed to normalize API response"
        }

class ConvexToolkit(Toolkit):
    def __init__(self):
        super().__init__(name="convex_toolkit")
        if not CONVEX_HTTP_URL:
            logger.warning("CONVEX_HTTP_URL not set - ConvexToolkit will fail at runtime")
            
        self.response_handler = response_handler
        
        # Register all the tool functions
        self.register(self.list_users)
        self.register(self.get_user_by_id)
        self.register(self.get_user_by_email)
        self.register(self.create_user)
        self.register(self.update_user)

    def process_response(self, response: Union[str, Dict]) -> str:
        parsed = self.response_handler.parse_response(response)
        return parsed.to_agent_string()

    # --- User Management Functions ---
    async def list_users(self) -> str:
        """
        List all users from the Convex backend.
        """
        response = await list_users()
        return self.process_response(response)

    async def get_user_by_id(self, user_id: str) -> str:
        """
        Get a user by their ID from the Convex backend.
        """
        response = await get_user_by_id(user_id)
        return self.process_response(response)

    async def get_user_by_email(self, email: str) -> str:
        """
        Get a user by their email from the Convex backend.
        """
        response = await get_user_by_email(email)
        return self.process_response(response)

    async def create_user(self, name: str, email: str, image: Optional[str] = None, user_id: Optional[str] = None) -> str:
        """
        Create a new user in the Convex backend.
        """
        response = await create_user(name=name, email=email, image=image, user_id=user_id)
        return self.process_response(response)

    async def update_user(self, user_id: str, name: Optional[str] = None, email: Optional[str] = None, image: Optional[str] = None) -> str:
        """
        Update a user's information in the Convex backend.
        """
        response = await update_user(user_id=user_id, name=name, email=email, image=image)
        return self.process_response(response)