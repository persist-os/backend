from fastapi import APIRouter, Depends, HTTPException, status, Form, Body
from typing import Any, Dict, Optional
import httpx
import os
import logging
from urllib.parse import urlencode
from fastapi.responses import RedirectResponse, JSONResponse
import json
from app.agents.instagram_agent import instagram_agent

router = APIRouter()

from fastapi import Form, Query

# Set up a logger for this module
logger = logging.getLogger("ig_api")

@router.post("/instagram-token")
async def get_instagram_token(
    code: Optional[str] = Form(None),
    code_json: Optional[Dict[str, Any]] = Body(None)
):
    """
    Exchanges the Instagram code for a long-lived access token and fetches user data using the Instagram API agent.
    This endpoint accepts both form data and JSON requests.
    """
    actual_code = code
    
    # If code wasn't provided as form data, check if it was provided as JSON
    if not actual_code and code_json:
        actual_code = code_json.get("code")
    
    if not actual_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Code is required"
        )
    
    logger.info(f"Received request at /instagram-token with code length: {len(actual_code)}")
    print(f"Received request at /instagram-token with code length: {len(actual_code)}")
    
    # Only print the first few characters for security
    safe_code = actual_code[:10] + "..." if len(actual_code) > 10 else actual_code
    logger.info(f"Code (truncated): {safe_code}")
    print(f"Code (truncated): {safe_code}")
    
    try:
        logger.info("Calling Instagram agent to process code")
        instagram_data = await instagram_agent.store_instagram_data(actual_code)
        logger.info(f"Successfully retrieved data for user: {instagram_data.username}")
        return {
            "access_token": instagram_data.access_token,
            "user_id": instagram_data.user_id,
            "username": instagram_data.username,
            "user_data": instagram_data.user_data,
            "media_data": instagram_data.media_data
        }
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
        # Call the analyze_instagram function to get the data
        access_token = await instagram_agent.analyze_instagram(user_id="test_user") # Replace with actual user ID
        return {"access_token": access_token}
    except Exception as e:
        logger.error(f"Error fetching Instagram analytics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

@router.get("/instagram-callback")
async def instagram_callback(code: str):
    """
    This endpoint handles the redirect from Instagram after the user authorizes the app.
    It directly processes the code and returns the Instagram data as JSON.
    """
    logger.info(f"Received callback at /instagram-callback with code length: {len(code)}")
    print(f"Received callback at /instagram-callback with code length: {len(code)}")
    
    # Only print the first few characters for security
    safe_code = code[:10] + "..." if len(code) > 10 else code
    logger.info(f"Code (truncated): {safe_code}")
    print(f"Code (truncated): {safe_code}")
    
    try:
        logger.info("Directly processing Instagram code")
        # Directly process the Instagram code
        instagram_data = await instagram_agent.store_instagram_data(code)
        
        logger.info(f"Successfully retrieved data for user: {instagram_data.username}")
        # Return the data as JSON
        return {
            "access_token": instagram_data.access_token,
            "user_id": instagram_data.user_id,
            "username": instagram_data.username,
            "user_data": instagram_data.user_data,
            "media_data": instagram_data.media_data
        }
    except Exception as e:
        logger.error(f"Error in Instagram callback: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

from fastapi.responses import RedirectResponse