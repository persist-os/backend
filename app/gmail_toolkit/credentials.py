"""
Credential management for Gmail API access.
Handles fetching and constructing Google API credentials from Convex tokens.
"""
import os
from google.oauth2.credentials import Credentials
from agno.utils.log import logger
from app.convex_toolkit import ConvexToolkit

async def get_gmail_credentials(user_id: str) -> Credentials:
    """
    Retrieves authenticated Gmail API credentials for a given user.
    Fetches OAuth tokens stored in Convex for the specified user_id and constructs a google.oauth2.credentials.Credentials object.
    """
    logger.info(f"Attempting to get Gmail token for user {user_id} from Convex.")
    convex_toolkit = ConvexToolkit()
    try:
        # Get tokens from Convex
        token_response = await convex_toolkit.get_gmail_token(user_id)
        logger.info(f"Got token response: {token_response}")
        
        # First, check for the nested structure with 'token' key
        if isinstance(token_response, dict) and token_response.get("success") and isinstance(token_response.get("data"), dict):
            token_data = token_response.get("data")
            
            # First try direct access
            access_token = token_data.get("accessToken")
            refresh_token = token_data.get("refreshToken")
            
            # If not found, look in nested token structure
            if not access_token and "token" in token_data and isinstance(token_data["token"], dict):
                token = token_data["token"]
                access_token = token.get("accessToken")
                refresh_token = token.get("refreshToken")
                
            if not access_token:
                logger.error(f"No access token found in response: {token_data}")
                raise ValueError(f"No access token found for user {user_id}")
                
            # Create and return credentials object
            client_id = os.environ.get("GOOGLE_CLIENT_ID")
            client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
            if not client_id or not client_secret:
                raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables must be set.")
                
            credentials = Credentials(
                token=access_token,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=client_id,
                client_secret=client_secret,
                scopes=[
                    "https://www.googleapis.com/auth/gmail.readonly",
                    "https://www.googleapis.com/auth/gmail.modify",
                    "https://www.googleapis.com/auth/gmail.send"
                ]
            )
            
            logger.info(f"Successfully created credentials for user {user_id}")
            return credentials
                
        # If we get here, something is wrong with the token response
        logger.error(f"Invalid token response format: {token_response}")
        raise ValueError(f"Could not get valid Gmail tokens for user {user_id}")            
    except Exception as e:
        logger.exception(f"Error getting Gmail credentials: {e}")
        raise ValueError(f"Error getting Gmail credentials: {e}")
