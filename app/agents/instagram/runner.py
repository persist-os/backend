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
    Analyze an Instagram post using the Instagram post agent.
    
    Args:
        post_id: The ID of the Instagram post to analyze
        user_id: The ID of the user who owns the post
    
    Returns:
        Dict[str, Any]: The analysis result as a dictionary
        
    """
    start_time = time.time()
    
    # Get Instagram access token from Convex
    try:
        # Fetch the access token
        token_response = await get_instagram_tokens(user_id)
        
        # Debug: Print the full response structure
        print(f"Convex token response: {json.dumps(token_response, indent=2)}")
        
        if not token_response or not token_response.get('success'):
            return {"error": "Could not fetch Instagram tokens from Convex.", "user_id": user_id}
            
        # Check if tokens exist in the response
        if not token_response.get('data', {}).get('tokens'):
            return {"error": "No tokens found in the Convex response.", "user_id": user_id, "response": token_response}
        
        # Get the first token from the tokens array
        token_data = token_response['data']['tokens'][0]
        
        # Extract the access token and account ID from the token data
        if 'accessToken' in token_data:
            access_token = token_data['accessToken']
            print(f"Successfully extracted access token: {access_token[:10]}...")
            
            # Also extract the account ID if available
            account_id = token_data.get('accountId')
            if account_id:
                print(f"Found Instagram account ID: {account_id}")
                os.environ["INSTAGRAM_ACCOUNT_ID"] = str(account_id)
        else:
            return {"error": "Access token not found in token data.", "user_id": user_id, "token_data": token_data}
        
    except Exception as e:
        return {
            "error": f"Error initializing Instagram client: {str(e)}",
            "post_id": post_id,
            "user_id": user_id
        }
    
    # Set the access token in environment for toolkit functions
    os.environ["INSTAGRAM_ACCESS_TOKEN"] = access_token
    
    try:
        # Fetch basic media info using the toolkit
        logger.info(f"Fetching media data for post ID: {post_id}")
        post_data = await fetch_media_by_id(post_id)
        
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
        try:
            logger.info(f"Fetching insights for post ID: {post_id}")
            insights_data = await fetch_media_insights(post_id)
            
            # Check if there was an error fetching insights
            if 'error' in insights_data:
                error_msg = insights_data.get('error', {}).get('message', 'Unknown error')
                logger.warning(f"Error fetching insights for post {post_id}: {error_msg}")
            else:
                # Process insights into metrics
                if 'data' in insights_data:
                    for insight in insights_data['data']:
                        if 'values' in insight and insight['values']:
                            metric_name = insight['name']
                            metric_value = insight['values'][0].get('value', 0)
                            metrics[metric_name] = metric_value
                    logger.info(f"Processed metrics for post {post_id}: {metrics}")
        except Exception as e:
            logger.warning(f"Could not fetch insights for post {post_id}: {str(e)}")
            # Continue with the analysis even if insights fail
        
        # Get comments using the toolkit function
        try:
            logger.info(f"Fetching comments for post ID: {post_id}")
            comments_response = await fetch_media_comments(post_id)
            
            # Check if there was an error fetching comments
            if 'error' in comments_response:
                error_msg = comments_response.get('error', {}).get('message', 'Unknown error')
                logger.warning(f"Error fetching comments for post {post_id}: {error_msg}")
                post_data['comments'] = []
            else:
                comments_data = comments_response.get('data', [])
                post_data['comments'] = comments_data
                logger.info(f"Fetched {len(comments_data)} comments for post {post_id}")
        except Exception as e:
            logger.warning(f"Could not fetch comments for post {post_id}: {str(e)}")
            post_data['comments'] = []
            
    except Exception as e:
        return {
            "error": f"Error fetching post data: {str(e)}",
            "post_id": post_id,
            "user_id": user_id
        }
    except Exception as e:
        return {
            "error": f"Error fetching post data from Instagram: {str(e)}",
            "post_id": post_id,
            "user_id": user_id
        }
    
    # Format data for analysis
    try:
        from app.agents.instagram.instagram_media import analyze_instagram_post
        
        # Extract metrics in the format expected by the analysis function
        metrics = {
            "likes": post_data.get('like_count', 0),
            "comments": len(post_data.get('comments', [])),
            "reach": metrics.get('reach', 0),
            "impressions": metrics.get('impressions', 0),
            "saved": metrics.get('saved', 0),
            "engagement": metrics.get('engagement', 0)
        }

        logger.info(f"Post data: {post_data}")
        logger.info(f"Metrics: {metrics}")
        
        # Call the analysis function
        try:
            analysis = await analyze_instagram_post(post_data=post_data, metrics=metrics)
        except Exception as e:
            logger.error(f"Error during analysis: {e}")
            return {
                "error": f"Error analyzing post: {str(e)}",
                "post_id": post_id,
                "user_id": user_id,
                "post_data_available": bool(post_data)
            }
        # Convert to dict if it's a Pydantic model
        if hasattr(analysis, 'dict'):
            analysis = analysis.dict()
            
        # Add metadata
        analysis['metadata'] = {
            'post_id': post_id,
            'user_id': user_id,
            'processing_time_seconds': time.time() - start_time,
            'data_source': 'Instagram Graph API'
        }
        
        return analysis
        
    except Exception as e:
        return {
            "error": f"Error analyzing post: {str(e)}",
            "post_id": post_id,
            "user_id": user_id,
            "post_data_available": bool(post_data)
        }