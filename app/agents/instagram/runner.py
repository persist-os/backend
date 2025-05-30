import json
import time
from typing import Dict, Any, Optional
import asyncio
import os
import logging
from datetime import datetime, timedelta, timezone
from app.agents.instagram.instagram_user import instagram_user_agent
from app.agents.instagram.instagram_comments import instagram_comments_agent
from app.agents.instagram.instagram_media import instagram_media_agent
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_comments import fetch_comments_for_media
from app.instagram_toolkit.fetch_media_by_id import fetch_media_by_id, fetch_media_insights, fetch_media_comments
from app.convex_toolkit.api.insta_convex import get_instagram_tokens
from app.agents.instagram.instagram_activity import instagram_activity_agent
from app.agents.instagram.instagram_activity import InstagramActivity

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

async def analyze_instagram_activity(user_id: str, agent_input: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyzes Instagram activity with improved error handling and fallback mechanisms.
    
    Args:
        user_id: The user ID for the analysis
        agent_input: The input data for the agent
        
    Returns:
        Dictionary containing the analysis results
    """
    try:
        # First try with the agent
        activity_analysis = instagram_activity_agent.run(agent_input, stream=False)
        
        if not activity_analysis:
            logger.warning("Agent returned no response, using input data")
            return {
                "success": True,
                "user_id": user_id,
                "analysis": agent_input
            }
        
        # Get the response content
        analysis_data = activity_analysis.content
        
        # If response is a string, try to parse it
        if isinstance(analysis_data, str):
            try:
                analysis_data = json.loads(analysis_data)
            except json.JSONDecodeError:
                logger.error(f"Failed to parse response as JSON: {analysis_data}")
                return {
                    "success": True,
                    "user_id": user_id,
                    "analysis": agent_input
                }
        
        # If response is not a dict, use input data
        if not isinstance(analysis_data, dict):
            logger.error(f"Response is not a dictionary: {type(analysis_data)}")
            return {
                "success": True,
                "user_id": user_id,
                "analysis": agent_input
            }
        
        # Ensure all required fields are present and not empty
        for field in ["last_post", "posting_frequency", "media_distribution"]:
            if field not in analysis_data or not analysis_data[field]:
                logger.warning(f"Missing or empty field {field}, using input data")
                analysis_data[field] = agent_input[field]
        
        return {
            "success": True,
            "user_id": user_id,
            "analysis": analysis_data
        }
        
    except Exception as e:
        logger.error(f"Error in analyze_instagram_activity: {str(e)}")
        # On any error, return the input data
        return {
            "success": True,
            "user_id": user_id,
            "analysis": agent_input
        }

async def user_analytics(user_id: str) -> Dict[str, Any]:
    """
    Analyze an Instagram user's post activity using the provided user ID.
    
    Args:
        user_id: The user ID to fetch and analyze post data for
        
    Returns:
        Dictionary containing the post activity analysis results
    """
    try:
        # First fetch the Instagram token from Convex
        logger.info(f"Fetching Instagram token for user ID: {user_id}")
        tokens = await get_instagram_tokens(user_id)
        
        if not tokens or not isinstance(tokens, list) or len(tokens) == 0:
            logger.error(f"No Instagram token found for user {user_id}")
            return {
                "error": "No Instagram access token available",
                "user_id": user_id
            }
            
        # Get the first token from the list
        token = tokens[0]
        if not token or 'accessToken' not in token:
            logger.error(f"Invalid token format for user {user_id}")
            return {
                "error": "Invalid token format",
                "user_id": user_id
            }
            
        access_token = token['accessToken']
        
        # Fetch media data for content activity analysis
        logger.info(f"Fetching media data for user ID: {user_id}")
        media_data = await fetch_media_data(access_token)
        
        if 'error' in media_data:
            error_msg = media_data.get('error', 'Unknown error')
            logger.error(f"Error fetching Instagram media data for {user_id}: {error_msg}")
            return {
                "error": f"Error from Instagram API: {error_msg}",
                "user_id": user_id,
                "api_response": media_data
            }
        
        # Initialize content activity tracking
        content_activity = {
            "last_post_dates": {
                "regular_post": None,
                "carousel": None,
                "reel": None,
                "story": None
            },
            "posting_frequency": {
                "has_recent_posts": False,
                "average_days_between_posts": None,
                "total_posts_last_7_days": 0
            }
        }
        
        # Process media data for last post dates and posting frequency
        if media_data and 'data' in media_data:
            # Get current date and 7 days ago
            current_date = datetime.now(timezone.utc)
            seven_days_ago = current_date - timedelta(days=7)
            
            # Track posts within last 7 days
            recent_posts = []
            
            for media in media_data['data']:
                # Fix timezone format by adding colon if missing
                timestamp_str = media['timestamp']
                if timestamp_str.endswith('+0000'):
                    timestamp_str = timestamp_str[:-5] + '+00:00'
                elif timestamp_str.endswith('-0000'):
                    timestamp_str = timestamp_str[:-5] + '-00:00'
                elif timestamp_str.endswith('Z'):
                    timestamp_str = timestamp_str[:-1] + '+00:00'
                timestamp = datetime.fromisoformat(timestamp_str)
                
                # Ensure timestamp is timezone-aware
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                
                # Track last post dates by type
                media_type = media['media_type']
                if media_type == 'IMAGE':
                    if not content_activity['last_post_dates']['regular_post'] or timestamp > content_activity['last_post_dates']['regular_post']:
                        content_activity['last_post_dates']['regular_post'] = timestamp
                elif media_type == 'CAROUSEL_ALBUM':
                    if not content_activity['last_post_dates']['carousel'] or timestamp > content_activity['last_post_dates']['carousel']:
                        content_activity['last_post_dates']['carousel'] = timestamp
                elif media_type == 'VIDEO':
                    # Check if it's a reel (you might need to add additional checks based on your API response)
                    if not content_activity['last_post_dates']['reel'] or timestamp > content_activity['last_post_dates']['reel']:
                        content_activity['last_post_dates']['reel'] = timestamp
                
                # Track posts within last 7 days
                if timestamp >= seven_days_ago:
                    recent_posts.append(timestamp)
            
            # Calculate posting frequency for last 7 days
            if recent_posts:
                content_activity['posting_frequency']['has_recent_posts'] = True
                content_activity['posting_frequency']['total_posts_last_7_days'] = len(recent_posts)
                
                if len(recent_posts) > 1:
                    # Sort posts by date
                    recent_posts.sort()
                    # Calculate average days between posts
                    total_days = (recent_posts[-1] - recent_posts[0]).days
                    if total_days > 0:
                        avg_days = total_days / (len(recent_posts) - 1)
                        content_activity['posting_frequency']['average_days_between_posts'] = round(avg_days, 2)
        
        # Calculate media distribution
        total_posts = sum(1 for date in content_activity['last_post_dates'].values() if date is not None)
        media_distribution = {
            "regular_post": None,
            "carousel": None,
            "reel": None,
            "story": None
        }
        
        if total_posts > 0:
            for post_type, date in content_activity['last_post_dates'].items():
                if date is not None:
                    # Calculate percentage and format as string with % symbol
                    percentage = round((1 / total_posts) * 100, 1)
                    media_distribution[post_type] = f"{percentage}%"
        
        # Format the last post date
        last_post_str = None
        most_recent_post = max((date for date in content_activity['last_post_dates'].values() if date is not None), default=None)
        most_recent_type = None
        if most_recent_post:
            for post_type, date in content_activity['last_post_dates'].items():
                if date == most_recent_post:
                    most_recent_type = post_type.replace('_', ' ').title()
                    break
            days_ago = (datetime.now(timezone.utc) - most_recent_post).days
            if days_ago == 0:
                last_post_str = "today"
            elif days_ago == 1:
                last_post_str = "yesterday"
            else:
                last_post_str = f"{days_ago} days ago"
        
        # Prepare the input for the agent
        agent_input = {
            "last_post": {
                "date": most_recent_post.isoformat() if most_recent_post else None,
                "type": most_recent_type,
                "time_ago": last_post_str
            },
            "posting_frequency": {
                "average_days_between_posts": str(content_activity['posting_frequency']['average_days_between_posts']) if content_activity['posting_frequency']['average_days_between_posts'] is not None else None,
                "has_recent_posts": content_activity['posting_frequency']['has_recent_posts'],
                "total_posts_last_7_days": str(content_activity['posting_frequency']['total_posts_last_7_days'])
            },
            "media_distribution": {
                "regular_post": media_distribution["regular_post"],
                "carousel": media_distribution["carousel"],
                "reel": media_distribution["reel"],
                "story": media_distribution["story"]
            }
        }
        
        # Run the analysis using the new analyze_instagram_activity function
        from app.agents.instagram.instagram_activity import analyze_instagram_activity
        analysis = await analyze_instagram_activity(agent_input)
        
        return {
            "success": True,
            "user_id": user_id,
            "analysis": analysis
        }
        
    except Exception as e:
        logger.error(f"Error analyzing user {user_id}: {str(e)}")
        return {
            "error": f"Error analyzing user: {str(e)}",
            "user_id": user_id
        }