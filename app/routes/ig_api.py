from fastapi import APIRouter, Depends, HTTPException, status, Form
from typing import Any, Dict
import httpx
import os
from urllib.parse import urlencode
from fastapi.responses import RedirectResponse
import json

router = APIRouter()

@router.post("/instagram-token")
async def get_instagram_token(code: str = Form(...)):
    """
    Exchanges the Instagram code for a long-lived access token and fetches user data.
    """
    print('Received request at /instagram-token')
    print('Code received:', code)
    try:
        # Exchange code for short-lived access token
        token_url = "https://api.instagram.com/oauth/access_token"
        token_data = {
            "client_id": os.environ.get("INSTAGRAM_CLIENT_ID"),
            "client_secret": os.environ.get("INSTAGRAM_CLIENT_SECRET"),
            "grant_type": "authorization_code",
            "redirect_uri": os.environ.get("INSTAGRAM_REDIRECT_URI"),
            "code": code
        }
        async with httpx.AsyncClient() as client:
            token_response = await client.post(token_url, data=token_data)
            token_response.raise_for_status()
            token_json = token_response.json()

        access_token = token_json.get("access_token")

        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to retrieve access token from Instagram API",
            )

        # Exchange short-lived token for long-lived token
        long_lived_token_url = "https://graph.instagram.com/access_token"
        long_lived_token_params = {
            "grant_type": "ig_exchange_token",
            "client_secret": os.environ.get("INSTAGRAM_CLIENT_SECRET"),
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
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to retrieve long-lived access token from Instagram API",
            )

        # Get User ID and Username
        user_url = "https://graph.instagram.com/me"
        user_fields = "id,user_id,username,name,account_type,profile_picture_url,followers_count,follows_count,media_count"
        user_params = {"fields": user_fields, "access_token": long_lived_access_token}

        async with httpx.AsyncClient() as client:
            user_response = await client.get(user_url, params=user_params)
            user_response.raise_for_status()
            user_data = user_response.json()
            print("User Data:", user_data)

        # Get User Media
        media_url = "https://graph.instagram.com/me/media"
        media_fields = "id,caption,media_type,media_url,permalink,thumbnail_url,username"
        media_params = {"fields": media_fields, "access_token": long_lived_access_token}

        async with httpx.AsyncClient() as client:
            media_response = await client.get(media_url, params=media_params)
            media_response.raise_for_status()
            media_data = media_response.json()
            print("User Media:", media_data)

        print(json.dumps({**long_lived_token_data, "userData": user_data, "mediaData": media_data}, indent=2))
        return {**long_lived_token_data, "userData": user_data, "mediaData": media_data}

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code, detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

@router.get("/instagram-callback")
async def instagram_callback(code: str):
    """
    This endpoint handles the redirect from Instagram after the user authorizes the app.
    It extracts the code from the URL parameters and sends it to the /instagram-token endpoint.
    """
    redirect_url = f"/static/instagram.html?code={code}"
    return RedirectResponse(redirect_url, status_code=302)

from fastapi.responses import RedirectResponse