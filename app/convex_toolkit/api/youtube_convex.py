import os
import json
import time
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def save_youtube_token(
    user_id: str,
    youtube_id: str,
    username: str,
    access_token: str,
    refresh_token: str,
) -> Dict[str, Any]:
    """
    Save YouTube OAuth tokens to Convex.
    
    Args:
        user_id (str): The user's ID in our system
        youtube_id (str): The YouTube channel ID
        username (str): The YouTube channel name
        access_token (str): The OAuth access token
        refresh_token (str): The OAuth refresh token
        
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Prepare the arguments for the mutation
    args = {
        "userId": user_id,
        "youtubeId": youtube_id,
        "username": username,
        "accessToken": access_token,
        "refreshToken": refresh_token,
    }

    try:
        # Call the Convex API using the generic function
        response = call_convex_api("api/saveYoutubeToken", method="POST", args=args)
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)
    
def get_youtube_token(
    user_id: str,
) -> Dict[str, Any]:
    """
    Get YouTube OAuth tokens from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        
    Returns:
        Dict[str, Any]: Response containing the tokens
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Construct the correct HTTP path based on the Hono route
    path = f"/api/users/{user_id}/youtube/credentials" # Construct the path with user_id

    try:
        # Call the Convex API using the correct HTTP endpoint path
        # Pass None for args if they are part of the path for GET requests
        # Adjust if call_convex_api expects args differently for path parameters
        response = call_convex_api(path, method="GET", args=None) # Use the constructed path, args likely not needed for GET
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

def store_video_analysis(
    user_id: str,
    video_id: str,
    analysis_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Store YouTube video analysis data in Convex.
    
    Args:
        user_id (str): The user's ID in our system
        video_id (str): The YouTube video ID
        analysis_data (Dict[str, Any]): The analysis data to store
        
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Create a minimal version of the analysis data
    minimal_data = {
        "videoId": video_id,
        "analysisDate": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # Only keep the AI analysis, discard raw data
    if "aiAnalysis" in analysis_data:
        minimal_data["aiAnalysis"] = analysis_data["aiAnalysis"]
    else:
        # Keep only the most important fields and truncate long text
        essential_fields = [
            "mainTopics", "contentType", "engagementTriggers", 
            "performanceScore", "performanceScoreExplanation"
        ]
        
        for field in essential_fields:
            if field in analysis_data:
                if isinstance(analysis_data[field], str) and len(analysis_data[field]) > 1000:
                    minimal_data[field] = analysis_data[field][:1000] + "... [truncated]"
                else:
                    minimal_data[field] = analysis_data[field]
    
    # Prepare the arguments for the mutation body
    # The Hono endpoint expects only analysisData in the body, userId and videoId are path params
    args_body = {
        "analysisData": minimal_data
    }

    # Construct the correct Hono endpoint path including userId and videoId
    path = f"/api/users/{user_id}/youtube/videos/{video_id}/analysis"

    # Log payload size (using the body arguments)
    payload_size = len(json.dumps(args_body))
    print(f"Payload size: {payload_size / 1000:.2f} KB")

    try:
        # First try a small test request to verify connectivity
        test_response = call_convex_api("api/health", method="GET")
        if not test_response.get("success"):
            print("Warning: Basic connectivity test to Convex failed")

        # Call the Convex API using the correct Hono endpoint path and body arguments
        response = call_convex_api(
            path, # Use the constructed Hono path
            method="POST",
            args=args_body, # Send the expected body
            timeout=60  # Increase timeout for large payloads
        )
        return response

    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)