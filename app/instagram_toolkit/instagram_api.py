import httpx
from typing import Dict, Any, Tuple, List
import logging

logger = logging.getLogger(__name__)
INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def exchange_code_for_token(code: str, client_id: str, client_secret: str, redirect_uri: str) -> Dict[str, Any]:
    """Exchange code for long-lived access token and fetch user data and media."""
    async with httpx.AsyncClient() as client:
        try:
            # Exchange code for short-lived token
            logger.info("Exchanging code for short-lived token")
            token_response = await client.post(
                "https://api.instagram.com/oauth/access_token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                    "code": code
                }
            )
            token_response.raise_for_status()
            token_data = token_response.json()
            
            # Extract user_id and short-lived token
            short_lived_token = token_data["access_token"]
            user_id = token_data["user_id"]
            
            logger.info(f"Successfully exchanged code for short-lived token for user ID: {user_id}")

            # Exchange short-lived token for long-lived token
            logger.info("Exchanging short-lived token for long-lived token")
            long_lived_response = await client.get(
                f"{INSTAGRAM_API_BASE}/access_token",
                params={
                    "grant_type": "ig_exchange_token",
                    "client_secret": client_secret,
                    "access_token": short_lived_token
                }
            )
            long_lived_response.raise_for_status()
            long_lived_data = long_lived_response.json()
            
            # Extract long-lived token and expiration
            access_token = long_lived_data["access_token"]
            expires_in = long_lived_data.get("expires_in", 5184000)  # Default 60 days in seconds
            
            logger.info(f"Successfully exchanged for long-lived token for user ID: {user_id}")
            
            # Return token information
            return {
                "access_token": access_token,
                "user_id": user_id,
                "expires_in": expires_in,
                "token_type": "bearer"
            }
            
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error during token exchange: {e.response.status_code} {e.response.text}")
            raise ValueError(f"Error exchanging Instagram code: {e.response.text}")
        except httpx.RequestError as e:
            logger.error(f"Network error during token exchange: {str(e)}")
            raise ValueError(f"Network error exchanging Instagram code: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error during token exchange: {str(e)}")
            raise ValueError(f"Error exchanging Instagram code: {str(e)}")

async def fetch_user_data_and_media(access_token: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Fetch user data and media from Instagram Graph API using a long-lived access token."""
    async with httpx.AsyncClient() as client:
        try:
            # Fetch user data
            logger.info("Fetching user profile data")
            user_response = await client.get(
                f"{INSTAGRAM_API_BASE}/me",
                params={
                    "fields": "id,username,account_type,media_count",
                    "access_token": access_token
                }
            )
            user_response.raise_for_status()
            user_data = user_response.json()
            
            logger.info(f"Successfully fetched profile data for user ID: {user_data.get('id')}")
            
            # Fetch media data
            logger.info("Fetching user media data")
            media_response = await client.get(
                f"{INSTAGRAM_API_BASE}/me/media",
                params={
                    "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,timestamp,username",
                    "access_token": access_token,
                    "limit": 50  # Adjust as needed
                }
            )
            media_response.raise_for_status()
            media_data = media_response.json().get("data", [])
            
            logger.info(f"Successfully fetched {len(media_data)} media items")
            
            return user_data, media_data
            
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error fetching data: {e.response.status_code} {e.response.text}")
            raise ValueError(f"Error fetching Instagram data: {e.response.text}")
        except httpx.RequestError as e:
            logger.error(f"Network error fetching data: {str(e)}")
            raise ValueError(f"Network error fetching Instagram data: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error fetching data: {str(e)}")
            raise ValueError(f"Error fetching Instagram data: {str(e)}")