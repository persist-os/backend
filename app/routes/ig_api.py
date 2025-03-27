from fastapi import APIRouter, Depends, HTTPException, status, Form
from typing import Any, Dict
import httpx
import os
from urllib.parse import urlencode
from fastapi.responses import RedirectResponse
import json
from app.agents.instagram_agent import instagram_agent

router = APIRouter()

from fastapi import Form

@router.post("/instagram-token")
async def get_instagram_token(code: str = Form(...)):
    """
    Exchanges the Instagram code for a long-lived access token and fetches user data using the Instagram API agent.
    """
    print('Received request at /instagram-token')
    print(f"Received code: {code}")
    try:
        instagram_data = await instagram_agent.get_instagram_data(code)
        return {
            "access_token": instagram_data.access_token,
            "user_id": instagram_data.user_id,
            "username": instagram_data.username,
            "user_data": instagram_data.user_data,
            "media_data": instagram_data.media_data
        }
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