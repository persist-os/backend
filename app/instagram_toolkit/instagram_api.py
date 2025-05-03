import httpx
from typing import Dict, Any, Tuple, List

INSTAGRAM_API_BASE = "https://graph.instagram.com"

async def exchange_code_for_token(code: str, client_id: str, client_secret: str, redirect_uri: str) -> Dict[str, Any]:
    """Exchange code for long-lived access token and fetch user data and media."""
    async with httpx.AsyncClient() as client:
        # Exchange code for short-lived token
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

        # Exchange short-lived token for long-lived token
        long_lived_response = await client.get(
            f"{INSTAGRAM_API_BASE}/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": client_secret,
                "access_token": token_data["access_token"]
            }
        )
        long_lived_response.raise_for_status()
        long_lived_data = long_lived_response.json()
        access_token = long_lived_data["access_token"]

        # Get user data
        user_response = await client.get(
            f"{INSTAGRAM_API_BASE}/me",
            params={
                "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
                "access_token": access_token
            }
        )
        user_response.raise_for_status()
        user_data = user_response.json()

        # Get user media
        media_response = await client.get(
            f"{INSTAGRAM_API_BASE}/me/media",
            params={
                "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,username",
                "access_token": access_token
            }
        )
        media_response.raise_for_status()
        media_data = media_response.json().get("data", [])

    return {
        "access_token": access_token,
        "user_data": user_data,
        "user_media": media_data
    }

async def fetch_user_data_and_media(access_token: str) -> Tuple[Dict[str, Any], list]:
    """Fetch user data and media from Instagram Graph API using a long-lived access token."""
    async with httpx.AsyncClient() as client:
        user_response = await client.get(
            f"{INSTAGRAM_API_BASE}/me",
            params={
                "fields": "id,username,account_type,profile_picture_url,followers_count,follows_count,media_count",
                "access_token": access_token
            }
        )
        user_response.raise_for_status()
        user_data = user_response.json()

        media_response = await client.get(
            f"{INSTAGRAM_API_BASE}/me/media",
            params={
                "fields": "id,caption,media_type,media_url,permalink,thumbnail_url,username",
                "access_token": access_token
            }
        )
        media_response.raise_for_status()
        media_data = media_response.json().get("data", [])

    return user_data, media_data

async def fetch_comments_for_media(access_token: str, media_id: str) -> List[Dict[str, Any]]:
    """Fetch comments for a given media ID from Instagram Graph API."""
    comments_url = f"{INSTAGRAM_API_BASE}/{media_id}/comments"
    params = {
        "fields": "id,text,username,timestamp,replies{id,text,username,timestamp}",
        "access_token": access_token
    }
    async with httpx.AsyncClient() as client:
        response = await client.get(comments_url, params=params)
        response.raise_for_status()
        data = response.json()
        return data.get("data", [])
