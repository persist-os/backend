from typing import Dict, Optional, Union, Any
import json
from dataclasses import dataclass

from agno.tools import Toolkit
from .api import (
    save_instagram_token,
    get_instagram_token,
    get_youtube_token,
    create_user,
    update_user,
    get_user_by_id,
    get_user_by_email,
    list_users,
    get_instagram_tokens,
    save_gmail_token,
    get_gmail_token,
    store_gmail_profile,
    store_all_gmail_data,
    create_conversation,
    add_message_to_conversation,
)
from .api.youtube_analysis import store_video_analysis
from app.config import CONVEX_HTTP_URL
from .api.gmail_convex import (
    save_gmail_token as save_gmail_token_api, 
    get_gmail_token as get_gmail_token_api,
    store_all_gmail_data as store_all_gmail_data_api,
    store_gmail_profile as store_gmail_profile_api,
    get_unreviewed_gmail_threads,
    update_gmail_thread_spam_status,
)
from .api.insta_convex import store_instagram_profile_data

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
        self.register(self.store_all_gmail_data)
        self.register(self.store_gmail_profile)
        self.register(self.get_persona)
        self.register(self.store_instagram_profile)

    # Add the async method for routes to use
    async def get_gmail_tokens(self, user_id: str) -> Dict[str, str]:
        """
        Async wrapper for get_gmail_token that returns tokens directly.
        This method is used by FastAPI routes.
        
        Args:
            user_id (str): The user's ID in our system
            
        Returns:
            Dict[str, str]: Dictionary containing access_token and refresh_token
        """
        # Validate user_id to ensure it's not a placeholder string
        if not user_id or user_id == "string":
            print(f"Invalid user_id provided: {user_id}")
            return None
            
        response = get_gmail_token_api(user_id=user_id)
        
        # Debug log the response
        print(f"Convex response for user_id={user_id}: {response}")
        
        # Handle response parsing directly rather than using process_response
        if isinstance(response, str):
            try:
                response = json.loads(response)
            except json.JSONDecodeError:
                print(f"Failed to parse response as JSON: {response}")
                return None
        
        if not isinstance(response, dict):
            print(f"Response is not a dictionary: {type(response)}")
            return None
            
        # Check if success is present and True
        if not response.get("success", False):
            print(f"Response indicates failure: {response}")
            return None
            
        token_data = response.get("data")
        print(f"Token data from response: {token_data}")
        
        if not token_data:
            print("No token data found in response")
            return None
            
        if not isinstance(token_data, dict):
            print(f"Token data is not a dictionary: {type(token_data)}")
            return None
        
        # The actual token is nested inside the 'token' key in the data
        token = token_data.get("token", {})
        if not token or not isinstance(token, dict):
            print(f"Token is not a valid dictionary: {token}")
            return None
            
        access_token = token.get("accessToken")
        refresh_token = token.get("refreshToken")
        
        if not access_token:
            print("No access token found in token data")
            return None
            
        return {
            "access_token": access_token,
            "refresh_token": refresh_token
        }

    def process_response(self, response: Union[str, Dict]) -> str:
        parsed = self.response_handler.parse_response(response)
        return parsed.to_agent_string()

    async def save_instagram_token(self, user_id: str, instagram_id: str, username: str, access_token: str, refresh_token: str) -> str:
        """Save Instagram OAuth tokens to Convex."""
        response = await save_instagram_token(
            user_id=user_id,
            instagram_id=instagram_id,
            username=username,
            access_token=access_token,
            refresh_token=refresh_token,
        )
        return self.process_response(response)

    async def get_instagram_token(self, user_id: str) -> str:
        """Get Instagram OAuth tokens from Convex."""
        response = await get_instagram_token(user_id=user_id)
        return self.process_response(response)

    async def save_youtube_token(self, user_id: str, youtube_id: str, username: str, access_token: str, refresh_token: str) -> str:
        """Save YouTube OAuth tokens to Convex."""
        response = await store_youtube_token(
            user_id=user_id,
            youtube_id=youtube_id,
            username=username,
            access_token=access_token,
            refresh_token=refresh_token,
        )
        return self.process_response(response)

    async def get_youtube_token(self, user_id: str) -> str:
        """Get YouTube OAuth tokens from Convex."""
        response = await get_youtube_token(user_id=user_id)
        return self.process_response(response)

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

    def store_video_analysis(self, user_id: str, video_id: str, analysis_data: dict) -> str:
        """
        Store YouTube video analysis data in Convex.
        """
        response = store_video_analysis(user_id=user_id, video_id=video_id, analysis_data=analysis_data)
        return self.process_response(response)

    def save_gmail_token(
        self,
        user_id: str,
        access_token: str,
        refresh_token: str,
        expiry_date: str,
        scope: str = "",
        token_type: str = "Bearer",
    ) -> str:
        """
        Save Gmail OAuth tokens to Convex.
        Args:
            user_id (str): The user's ID in our system
            access_token (str): The OAuth access token
            refresh_token (str): The OAuth refresh token
            expiry_date (str): The token expiry date
            scope (str, optional): The OAuth scope. Defaults to "".
            token_type (str, optional): The token type. Defaults to "Bearer".
        Returns:
            str: Response from Convex as a formatted string
        """
        response = save_gmail_token_api(
            user_id=user_id,
            access_token=access_token,
            refresh_token=refresh_token,
            expiry_date=expiry_date,
            scope=scope,
            token_type=token_type,
        )
        return self.process_response(response)

    def get_gmail_token(
        self,
        user_id: str,
    ) -> Dict[str, Any]:
        """
        Get Gmail OAuth tokens from Convex.
        Args:
            user_id (str): The user's ID in our system
        Returns:
            Dict[str, Any]: Dictionary containing token data in the format expected by get_gmail_credentials
        """
        # Get the raw response from the API
        response = get_gmail_token_api(user_id=user_id)
        
        # Log the response for debugging
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Raw response in get_gmail_token for user_id={user_id}: {response}")
        
        # Extract and return the token directly in the format expected by the credentials module
        if isinstance(response, dict) and response.get("success") and isinstance(response.get("data"), dict):
            token_data = response["data"]
            
            # Check if token is present in a nested structure
            if "token" in token_data and isinstance(token_data["token"], dict):
                token = token_data["token"]
                # Return a dictionary with success=True and the token data in the format expected
                return {
                    "success": True,
                    "data": {
                        "accessToken": token.get("accessToken"),
                        "refreshToken": token.get("refreshToken"),
                        "expiryDate": token.get("expiryDate"),
                        "tokenType": token.get("tokenType"),
                        "scope": token.get("scope")
                    }
                }
        
        # If we can't extract the token properly, process the response normally
        return response

    def store_all_gmail_data(
        self,
        user_id: str,
        account: Dict[str, Any],
        messages: list,
        threads: list
    ) -> str:
        """
        Store full Gmail profile (account + messages + threads) for a user.
        
        Args:
            user_id (str): The user's ID in our system
            account (Dict[str, Any]): The user's Gmail account information
            messages (list): List of Gmail messages
            threads (list): List of Gmail threads
            
        Returns:
            str: Response from Convex as a formatted string
        """
        response = store_all_gmail_data_api(
            user_id=user_id,
            account=account,
            messages=messages,
            threads=threads
        )
        return self.process_response(response)

    def store_gmail_profile(
        self,
        user_id: str,
        email: str,
        messages_total: int = None,
        threads_total: int = None,
        labels_total: int = None,
        history_id: str = None,
    ) -> str:
        """
        Store Gmail profile data for a user.
        
        Args:
            user_id (str): The user's ID in our system
            email (str): The user's Gmail email address
            messages_total (int, optional): Total number of messages
            threads_total (int, optional): Total number of threads
            labels_total (int, optional): Total number of labels
            history_id (str, optional): Gmail history ID
            
        Returns:
            str: Response from Convex as a formatted string
        """
        response = store_gmail_profile_api(
            user_id=user_id,
            email=email,
            messages_total=messages_total,
            threads_total=threads_total,
            labels_total=labels_total,
            history_id=history_id
        )
        return self.process_response(response)

    async def get_persona(self, user_id: str) -> str:
        """
        Get a user's persona from the Convex backend.
        """
        response = await convex_users.get_persona(user_id=user_id)
        return self.process_response(response)

    async def store_instagram_profile(
        self,
        user_id: str,
        account_id: str,
        username: str,
        profile_data: dict,
        created_at: int = None,
        updated_at: int = None,
    ) -> dict:
        """
        Store Instagram profile data via Convex HTTP action.
        """
        return await store_instagram_profile_data(
            user_id=user_id,
            account_id=account_id,
            username=username,
            profile_data=profile_data,
            created_at=created_at,
            updated_at=updated_at,
        )

    async def get_unreviewed_gmail_threads(self, user_id: str, limit: int = 25):
        return await get_unreviewed_gmail_threads(user_id, limit)

    async def update_gmail_thread_spam_status(self, user_id: str, thread_id: str, spam_status: str, spam_score: float = None, reviewed_by_user: bool = False, reviewed_at: int = None):
        return await update_gmail_thread_spam_status(user_id, thread_id, spam_status, spam_score, reviewed_by_user, reviewed_at)