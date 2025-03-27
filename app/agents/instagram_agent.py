"""Instagram API Agent"""

import os
import httpx
import logging
from typing import List, Optional
from agno.models.azure import AzureOpenAI
from pydantic import BaseModel, Field

from agno.agent import Agent
from app.config import (
    OPENAI_API_KEY, 
    OPENAI_API_BASE,
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI
)

# Set up logger for this module
logger = logging.getLogger("instagram_agent")

class InstagramData(BaseModel):
    access_token: str = Field(..., description="The Instagram access token")
    user_id: str = Field(..., description="The Instagram user ID")
    username: str = Field(..., description="The Instagram username")
    user_data: dict = Field(..., description="The Instagram user data")
    media_data: dict = Field(..., description="The Instagram media data")

class InstagramAgent:
    def __init__(self):
        self.agent = Agent(
            name="Instagram API Agent",
            model=AzureOpenAI(
                id="gpt-4o",
                api_key=OPENAI_API_KEY,
                azure_endpoint=OPENAI_API_BASE
            ),
            instructions="You are an agent that interacts with the Instagram API to retrieve user data.",
            description="This agent takes an Instagram code as input and returns the access token and user data.",
            response_model=InstagramData,
            structured_outputs=True,
            parse_response=True,
            debug_mode=True
        )

    async def get_instagram_data(self, code: str) -> InstagramData:
        """
        Exchanges the Instagram code for a long-lived access token and fetches user data.
        """
        try:
            # Exchange code for short-lived access token
            token_url = "https://api.instagram.com/oauth/access_token"
            
            # Use credentials from centralized config
            client_id = INSTAGRAM_CLIENT_ID
            client_secret = INSTAGRAM_CLIENT_SECRET
            redirect_uri = INSTAGRAM_REDIRECT_URI
            
            # Safety check - ensure redirect URI ends with /instagram-callback
            # This is critical for Instagram OAuth to work correctly
            if not redirect_uri.endswith("/instagram-callback"):
                error_msg = f"Invalid redirect URI: {redirect_uri}. Must end with /instagram-callback"
                logger.error(error_msg)
                print(error_msg)
                raise Exception(error_msg)
            
            # Log the parameters (with some data masked for security)
            logger.info(f"Instagram API exchange - client_id: {client_id}")
            logger.info(f"Instagram API exchange - redirect_uri: {redirect_uri}")
            logger.info(f"Instagram API exchange - code length: {len(code)}")
            print(f"Instagram API exchange - client_id: {client_id}")
            print(f"Instagram API exchange - redirect_uri: {redirect_uri}")
            print(f"Instagram API exchange - code length: {len(code)}")
            
            # Important: Instagram expects this data in application/x-www-form-urlencoded format
            token_data = {
                "client_id": client_id,
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code": code
            }
            
            # Log the exact data being sent (masking sensitive info)
            token_data_log = token_data.copy()
            token_data_log["client_secret"] = "***********"
            token_data_log["code"] = token_data_log["code"][:10] + "..." if len(token_data_log["code"]) > 10 else token_data_log["code"]
            logger.info(f"Token request data: {token_data_log}")
            print(f"Token request data: {token_data_log}")
            
            async with httpx.AsyncClient() as client:
                logger.info(f"Sending POST request to {token_url}")
                print(f"Sending POST request to {token_url}")
                
                # Ensure correct content type and encoding for Instagram API
                headers = {"Content-Type": "application/x-www-form-urlencoded"}
                
                # Make the request with proper headers and encoded form data
                token_response = await client.post(
                    token_url, 
                    data=token_data,
                    headers=headers
                )
                
                if not token_response.is_success:
                    error_text = token_response.text
                    logger.error(f"Error from Instagram API: {error_text}")
                    print(f"Error from Instagram API: {error_text}")
                    logger.error(f"Status code: {token_response.status_code}")
                    print(f"Status code: {token_response.status_code}")
                
                token_response.raise_for_status()
                token_json = token_response.json()

            access_token = token_json.get("access_token")

            if not access_token:
                logger.error("No access token in Instagram API response")
                print("No access token in Instagram API response")
                raise Exception("Failed to retrieve access_token from Instagram API")

            logger.info("Successfully obtained short-lived access token")
            print("Successfully obtained short-lived access token")

            # Exchange short-lived token for long-lived token
            long_lived_token_url = "https://graph.instagram.com/access_token"
            long_lived_token_params = {
                "grant_type": "ig_exchange_token",
                "client_secret": client_secret,
                "access_token": access_token,
            }
            async with httpx.AsyncClient() as client:
                long_lived_token_response = await client.get(
                    long_lived_token_url, params=long_lived_token_params
                )
                long_lived_token_response.raise_for_status()
                long_lived_token_data = long_lived_token_response.json()

            long_lived_access_token = long_lived_token_data.get("access_token")

            if not long_lived_access_token:
                raise Exception("Failed to retrieve long-lived access token from Instagram API")

            # Get User ID and Username
            user_url = "https://graph.instagram.com/me"
            user_fields = "id,user_id,username,name,account_type,profile_picture_url,followers_count,follows_count,media_count"
            user_params = {"fields": user_fields, "access_token": long_lived_access_token}

            async with httpx.AsyncClient() as client:
                user_response = await client.get(user_url, params=user_params)
                user_response.raise_for_status()
                user_data = user_response.json()

            # Get User Media
            media_url = "https://graph.instagram.com/me/media"
            media_fields = "id,caption,media_type,media_url,permalink,thumbnail_url,username"
            media_params = {"fields": media_fields, "access_token": long_lived_access_token}

            async with httpx.AsyncClient() as client:
                media_response = await client.get(media_url, params=media_params)
                media_response.raise_for_status()
                media_data = media_response.json()

            return InstagramData(
                access_token=long_lived_access_token,
                user_id=user_data.get("id"),
                username=user_data.get("username"),
                user_data=user_data,
                media_data=media_data
            )

        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error: {e}")
            print(f"HTTP error: {e}")
            raise Exception(f"HTTP error: {e}")
        except Exception as e:
            logger.error(f"Error: {e}")
            print(f"Error: {e}")
            raise Exception(f"Error: {e}")

instagram_agent = InstagramAgent()