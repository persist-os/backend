import json
import time
from typing import Dict, Any, Optional
import asyncio
import os
import logging
from app.agents.instagram.instagram_user import instagram_user_agent
from app.agents.instagram.instagram_comments import instagram_comments_agent
from app.agents.instagram.instagram_media import instagram_media_agent
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_comments import fetch_comments_for_media
from app.instagram_toolkit.fetch_media_by_id import fetch_media_by_id, fetch_media_insights, fetch_media_comments
from app.convex_toolkit.api.insta_convex import get_instagram_tokens

logger = logging.getLogger(__name__)

async def run_agent(agent_type: str, access_token: str, media_id: str = None) -> Dict[str, Any]:
    """
    Runs the specified Instagram agent with the given data and access token.
    Args:
        agent_type: The type of agent to run ("user", "comments", "media")
        access_token: The user's Instagram access token
        media_id: Optional media ID for comments/media agents
    Returns:
        Analysis result as a dictionary
    """
    try:
        if agent_type == "user":
            user_data = await fetch_user_data(access_token)
            media_data = await fetch_media_data(access_token)
            agent_input = f"""Analyze the Instagram user based on the provided data.\nUser Data: {user_data}\nPlease perform a comprehensive analysis following the JSON format specified in your instructions."""
            analysis_result = instagram_user_agent.run(agent_input, stream=False)
        elif agent_type == "comments":
            if media_id == "ig_comments.txt":
                from app.instagram_toolkit.load_comments import load_comments_from_file
                comments = load_comments_from_file("app/agents/ig_comments.txt")
                agent_input = f"""Analyze the Instagram comments based on the provided data.\nComments: {comments}\n\nPlease perform a comprehensive analysis following the JSON format specified in your instructions."""
            else:
                comments = await fetch_comments_for_media(media_id, access_token)
                agent_input = f"""Analyze the Instagram comments based on the provided data.\nComments: {comments}\n\nPlease perform a comprehensive analysis following the JSON format specified in your instructions."""
            analysis_result = instagram_comments_agent.run(agent_input, stream=False)
        elif agent_type == "media":
            media_data = await fetch_media_data(access_token)
            agent_input = f"""Analyze the Instagram media data based on the provided data.\nMedia Data: {media_data}\n\nPlease perform a comprehensive analysis following the JSON format specified in your instructions."""
            analysis_result = instagram_media_agent.run(agent_input, stream=False)
        else:
            return {"error": f"Invalid agent type: {agent_type}"}
        return analysis_result.content
    except Exception as e:
        return {"error": f"Agent execution failed: {str(e)}"}

async def analyze_post(post_id: str, user_id: str) -> Dict[str, Any]:
    """
    Analyze an Instagram post using the provided post ID and user ID.
    
    Args:
        post_id: The ID of the Instagram post to analyze
        user_id: The user ID to fetch the post for
        
    Returns:
        Dictionary containing the analysis results
    """
    try:
        # Get Instagram tokens from Convex
        tokens = await get_instagram_tokens(user_id)
        if not tokens or not tokens.get("success"):
            return {
                "error": "Failed to get Instagram tokens",
                "post_id": post_id,
                "user_id": user_id
            }
            
        # Extract access token
        access_token = tokens.get("data", {}).get("tokens", [{}])[0].get("accessToken")
        if not access_token:
            return {
                "error": "No access token found",
                "post_id": post_id,
                "user_id": user_id
            }
            
        # Set the access token in environment for toolkit functions
        os.environ["INSTAGRAM_ACCESS_TOKEN"] = access_token
        
        try:
            # Fetch basic media info using the toolkit
            logger.info(f"Fetching media data for post ID: {post_id}")
            post_data = await fetch_media_by_id(post_id, user_id)
            
            # Check if there was an error fetching the media data
            if 'error' in post_data:
                error_msg = post_data.get('error', {}).get('message', 'Unknown error')
                logger.error(f"Error fetching Instagram post {post_id}: {error_msg}")
                return {
                    "error": f"Error from Instagram API: {error_msg}",
                    "post_id": post_id,
                    "user_id": user_id,
                    "api_response": post_data
                }
            
            logger.info(f"Successfully fetched media data for post ID: {post_id}")
            
            # Get media insights
            metrics = {}
            
            # Run the analysis through the instagram_post_agent
            from app.agents.instagram.instagram_post import analyze_instagram_post
            analysis = await analyze_instagram_post(post_data=post_data, metrics=metrics)
            
            # Return the analysis results
            return {
                "success": True,
                "post_id": post_id,
                "user_id": user_id,
                "analysis": analysis
            }
            
        except Exception as e:
            logger.error(f"Error analyzing post {post_id}: {str(e)}")
            return {
                "error": f"Error analyzing post: {str(e)}",
                "post_id": post_id,
                "user_id": user_id
            }
            
    except Exception as e:
        return {
            "error": f"Error initializing Instagram client: {str(e)}",
            "post_id": post_id,
            "user_id": user_id
        }