"""Instagram API Agent"""

import os
import httpx
import logging
from typing import List, Optional
from pydantic import BaseModel, Field
from google import genai

from agno.agent import Agent
from agno.models.google import Gemini
from app.utility.google_credentials import get_credentials
from app.config import (
    GOOGLE_PROJECT_ID,
    GOOGLE_LOCATION,
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI
)
from app.convex_toolkit.api.intsa_convex import save_instagram_token

class InstagramData(BaseModel):
    access_token: str = Field(..., description="The Instagram access token")
    user_id: str = Field(..., description="The Instagram user ID")
    username: str = Field(..., description="The Instagram username")
    user_data: dict = Field(..., description="The Instagram user data")
    media_data: dict = Field(..., description="The Instagram media data")

class InstagramAgent:
    def __init__(self):
        # Initialize Gemini Client
        credentials = get_credentials()
        client = genai.Client(
            vertexai=True,
            project=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            credentials=credentials
        )
        
        self.agent = Agent(
            name="Instagram API Agent",
            model=Gemini(
                id="gemini-2.0-flash-exp", 
                vertexai=True,
                project_id=GOOGLE_PROJECT_ID,
                location=GOOGLE_LOCATION,
                client=client
            ),
            instructions="You are an agent that interacts with the Instagram API to retrieve user data.",
            description="This agent takes an Instagram code as input and returns the access token and user data.",
            response_model=InstagramData,
            parse_response=True,
            debug_mode=True
        )

    async def store_instagram_data(self, code: str) -> InstagramData:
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
            print(f"Token request data: {token_data_log}")

            async with httpx.AsyncClient() as client:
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

                token_response.raise_for_status()
                token_json = token_response.json()

            access_token = token_json.get("access_token")

            if not access_token:
                raise Exception("Failed to retrieve access_token from Instagram API")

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

            instagram_data = InstagramData(
                access_token=long_lived_access_token,
                user_id=user_data.get("id"),
                username=user_data.get("username"),
                user_data=user_data,
                media_data=media_data
            )

            # Call the convex function to save the data
            save_instagram_token(
                user_id="test_user", # Replace with the actual user ID
                instagram_id=user_data.get("id"),
                username=user_data.get("username"),
                access_token=long_lived_access_token,
                refresh_token="" # Instagram does not provide refresh token
            )

            return instagram_data

        except httpx.HTTPStatusError as e:
            raise Exception(f"HTTP error: {e}")
        except Exception as e:
            raise Exception(f"Error: {e}")

    async def analyze_instagram(self, user_id: str):
        """
        Fetches and analyzes Instagram data for a given user.
        """
        # Call the convex database for the access token of the user
        # TODO: Implement the logic to fetch the access token from Convex
        access_token = "YOUR_INSTAGRAM_ACCESS_TOKEN" # Replace with actual token retrieval
        return access_token


instagram_agent = InstagramAgent()