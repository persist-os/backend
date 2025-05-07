from fastapi import APIRouter, Depends, HTTPException, status, Form, Body
from typing import Any, Dict, Optional
import logging
from app.instagram_toolkit.instagram_api import exchange_code_for_token, fetch_user_data_and_media
from app.agents.instagram.instagram_agent import InstagramAnalysisAgent
from app.config import (
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI
)

router = APIRouter()

from fastapi import Form, Query

# Set up a logger for this module
logger = logging.getLogger("ig_api")

@router.post("/instagram-callback")
async def get_instagram_token(
    code: Optional[str] = Form(None),
    code_json: Optional[Dict[str, Any]] = Body(None)
):
    """
    Exchanges the Instagram code for a long-lived access token and fetches user data.
    This endpoint accepts both form data and JSON requests.
    """
    actual_code = code
    if not actual_code and code_json:
        actual_code = code_json.get("code")
    if not actual_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Code is required"
        )
    try:
        logger.info("Processing Instagram code")
        result = await exchange_code_for_token(
            actual_code,
            INSTAGRAM_CLIENT_ID,
            INSTAGRAM_CLIENT_SECRET,
            INSTAGRAM_REDIRECT_URI
        )
        # TODO: Save token to convex here
        return result
    except Exception as e:
        logger.error(f"Error processing Instagram token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

@router.get("/instagram-analytics")
async def get_instagram_analytics():
    """
    Fetches and analyzes Instagram data using the Instagram API agent.
    """
    try:
        # TODO: Fetch token from convex here
        ACCESS_TOKEN = "YOUR_LONG_LIVED_ACCESS_TOKEN_HERE"
        user_data, user_media = await fetch_user_data_and_media(ACCESS_TOKEN)
        agent = InstagramAnalysisAgent()
        analysis = agent.analyze_user(user_data, user_media)
        return {"analysis": analysis}
    except Exception as e:
        logger.error(f"Error fetching Instagram analytics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

from fastapi.responses import RedirectResponse