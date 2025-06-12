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
from app.agents.instagram.instagram_activity import analyze_instagram_activity
from app.instagram_toolkit.fetch_stories import fetch_stories
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.convex_toolkit.api.insta_convex import (
    get_instagram_post,
    get_post_insights,
    get_post_comments,
    get_instagram_tokens,
    store_instagram_tracker_analysis,
)

logger = logging.getLogger(__name__)

def fix_timezone_format(date_str: str) -> str:
    """Fix timezone format from +0000 to +00:00 for proper ISO parsing."""
    if not date_str:
        return date_str
    # Replace +0000 with +00:00 and -0000 with -00:00
    return date_str.replace('+0000', '+00:00').replace('-0000', '-00:00')

def format_time_ago(timedelta: timedelta) -> str:
    """Format timedelta into a human-readable string."""
    days = timedelta.days
    if days > 365:
        return f"{days // 365} years ago"
    elif days > 30:
        return f"{days // 30} months ago"
    elif days > 0:
        return f"{days} days ago"
    else:
        hours = timedelta.seconds // 3600
        if hours > 0:
            return f"{hours} hours ago"
        minutes = timedelta.seconds // 60
        return f"{minutes} minutes ago" if minutes > 0 else "just now"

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
                comments = await fetch_post_comments(media_id, access_token)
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
        # Fetch post data from Convex
        logger.info(f"Fetching post data for post ID: {post_id}")
        post_response = await get_instagram_post(user_id, post_id)
        
        if not post_response.get("success"):
            error_msg = post_response.get("error", "Unknown error")
            logger.error(f"Error fetching Instagram post {post_id}: {error_msg}")
            return {
                "error": f"Error from Convex API: {error_msg}",
                "post_id": post_id,
                "user_id": user_id
            }
        
        post_data = post_response.get("data", {})
        logger.info(f"Successfully fetched post data for post ID: {post_id}")
        
        # Fetch post insights from Convex
        logger.info(f"Fetching post insights for post ID: {post_id}")
        insights_response = await get_post_insights(user_id, post_id)
        insights_data = insights_response.get("data", {}) if insights_response.get("success") else {}
        
        # Fetch post comments from Convex
        logger.info(f"Fetching post comments for post ID: {post_id}")
        comments_response = await get_post_comments(user_id, post_id)
        comments_data = comments_response.get("data", {}) if comments_response.get("success") else {}
        
        # Combine all data for analysis
        metrics = {
            "insights": insights_data,
            "comments": comments_data
        }
        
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
    
async def user_analytics(user_id: str) -> Dict[str, Any]:
    """
    Analyze an Instagram user's post activity using the provided user ID.
    """
    try:
        logger.info(f"[DEBUG] Starting user_analytics for user_id: {user_id}")
        
        # Get Instagram tokens
        token_response = await get_instagram_tokens(user_id)
        logger.debug(f"[DEBUG] Token response: {json.dumps(token_response, indent=2)}")
        
        if not token_response.get("success"):
            logger.error(f"[DEBUG] Failed to fetch Instagram tokens: {token_response.get('error')}")
            return {
                "error": f"Failed to fetch Instagram tokens: {token_response.get('error')}",
                "user_id": user_id
            }
            
        # Get instagramAccountId from token data
        token_data = token_response.get("data", {}).get("tokens", {})
        instagram_account_id = token_data.get('instagramAccountId')
        logger.debug(f"[DEBUG] Instagram account ID: {instagram_account_id}")
        
        if not instagram_account_id:
            logger.error(f"[DEBUG] No instagramAccountId found in token data for user {user_id}")
            return {
                "error": "No instagramAccountId found in token data",
                "user_id": user_id
            }
        
        # Get the access token from the token data
        access_token = token_data.get('accessToken')
        if not access_token:
            logger.error(f"[DEBUG] No access token found in token data for user {user_id}")
            return {
                "error": "No access token found in token data",
                "user_id": user_id
            }
            
        logger.info(f"[DEBUG] Successfully retrieved access token for user {user_id}")
        
        # Fetch media data for content activity analysis
        logger.info(f"[DEBUG] Fetching media data for user ID: {user_id}")
        media_data = await fetch_media_data(access_token)
        logger.debug(f"[DEBUG] Media data response: {json.dumps(media_data, indent=2)}")
        
        # Fetch stories data
        logger.info(f"[DEBUG] Fetching stories data for user ID: {user_id}")
        stories_data = await fetch_stories(access_token)
        logger.debug(f"[DEBUG] Stories data response: {stories_data}")
        
        if 'error' in stories_data:
            logger.error(f"[DEBUG] Error fetching stories data for {user_id}: {stories_data.get('error')}")
            stories_data = {}
        
        if 'error' in media_data:
            error_msg = media_data.get('error', 'Unknown error')
            logger.error(f"[DEBUG] Error fetching Instagram media data for {user_id}: {error_msg}")
            logger.error(f"[DEBUG] Full media_data response: {media_data}")
            return {
                "error": f"Error from Instagram API: {error_msg}",
                "user_id": user_id,
                "api_response": media_data
            }
        
        # Process media data for last post dates and posting frequency
        if media_data and 'data' in media_data:
            logger.debug(f"[DEBUG] Processing {len(media_data['data'])} media items")
            # Get current date and 7 days ago
            current_date = datetime.now(timezone.utc)
            seven_days_ago = current_date - timedelta(days=7)
            
            # Track posts within last 7 days
            recent_posts = []
            
            # Initialize activity data structure
            activity_data = {
                "last_post": {
                    "date": None,
                    "type": None,
                    "time_ago": None
                },
                "posting_frequency": {
                    "has_recent_posts": False,
                    "average_days_between_posts": None,
                    "total_posts_last_7_days": "0"
                },
                "media_distribution": {
                    "regular_post": "0%",
                    "carousel": "0%",
                    "reel": "0%",
                    "story": "0%"
                }
            }
            logger.debug(f"[DEBUG] Initialized activity_data: {json.dumps(activity_data, indent=2)}")
            
            # Track post type counts
            post_type_counts = {
                "regular_post": 0,
                "carousel": 0,
                "reel": 0,
                "story": 0
            }
            
            for media in media_data['data']:
                logger.debug(f"[DEBUG] Processing media item: {media}")
                # Fix timezone format using our helper function
                timestamp_str = fix_timezone_format(media['timestamp'])
                timestamp = datetime.fromisoformat(timestamp_str)
                
                # Ensure timestamp is timezone-aware
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                
                # Track last post dates by type and count posts
                media_type = media['media_type']
                logger.debug(f"[DEBUG] Processing media type: {media_type} with timestamp: {timestamp}")
                
                # Count all posts regardless of date
                if media_type == 'IMAGE':
                    post_type_counts['regular_post'] += 1
                    if not activity_data['last_post']['date'] or timestamp > datetime.fromisoformat(fix_timezone_format(activity_data['last_post']['date'])):
                        activity_data['last_post'].update({
                            "date": timestamp.isoformat(),
                            "type": "regular_post",
                            "time_ago": format_time_ago(current_date - timestamp)
                        })
                elif media_type == 'CAROUSEL_ALBUM':
                    post_type_counts['carousel'] += 1
                    if not activity_data['last_post']['date'] or timestamp > datetime.fromisoformat(fix_timezone_format(activity_data['last_post']['date'])):
                        activity_data['last_post'].update({
                            "date": timestamp.isoformat(),
                            "type": "carousel",
                            "time_ago": format_time_ago(current_date - timestamp)
                        })
                elif media_type == 'VIDEO':
                    post_type_counts['reel'] += 1
                    if not activity_data['last_post']['date'] or timestamp > datetime.fromisoformat(fix_timezone_format(activity_data['last_post']['date'])):
                        activity_data['last_post'].update({
                            "date": timestamp.isoformat(),
                            "type": "reel",
                            "time_ago": format_time_ago(current_date - timestamp)
                        })
                
                # Check if post is within last 7 days
                if timestamp >= seven_days_ago:
                    recent_posts.append(media)
                    activity_data['posting_frequency']['total_posts_last_7_days'] = str(len(recent_posts))
            
            # Calculate average days between posts
            if len(media_data['data']) > 1:
                timestamps = [datetime.fromisoformat(fix_timezone_format(m['timestamp'])) for m in media_data['data']]
                timestamps.sort()
                total_days = (timestamps[-1] - timestamps[0]).days
                if total_days > 0:
                    activity_data['posting_frequency']['average_days_between_posts'] = str(round(total_days / (len(timestamps) - 1), 1))
            
            activity_data['posting_frequency']['has_recent_posts'] = len(recent_posts) > 0
            
            # Calculate media distribution percentages
            total_posts = sum(post_type_counts.values())
            logger.debug(f"[DEBUG] Media distribution calculation - Total posts: {total_posts}")
            logger.debug(f"[DEBUG] Post type counts: {json.dumps(post_type_counts, indent=2)}")
            
            if total_posts > 0:
                activity_data['media_distribution'] = {
                    k: f"{(v/total_posts)*100:.0f}%" 
                    for k, v in post_type_counts.items()
                }
                logger.debug(f"[DEBUG] Calculated media distribution: {json.dumps(activity_data['media_distribution'], indent=2)}")
            else:
                logger.debug("[DEBUG] No posts found for media distribution calculation")
            
            # Log final activity data before analysis
            logger.debug(f"[DEBUG] Final activity_data before analysis: {json.dumps(activity_data, indent=2)}")
        
        # Run the analysis through the instagram_activity_agent
        logger.info("[DEBUG] Running analysis through instagram_activity_agent")
        analysis = await analyze_instagram_activity(activity_data)
        logger.debug(f"[DEBUG] Analysis result: {json.dumps(analysis, indent=2)}")
        
        # Store the analysis in Convex
        logger.info(f"[DEBUG] Storing analysis in Convex for user ID: {user_id}")
        logger.debug(f"[DEBUG] Data being sent to Convex: {json.dumps(analysis, indent=2)}")
        store_response = await store_instagram_tracker_analysis(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            analysis=analysis
        )
        logger.debug(f"[DEBUG] Store response: {json.dumps(store_response, indent=2)}")
        
        if not store_response.get("success"):
            logger.error(f"[DEBUG] Error storing analysis in Convex: {store_response.get('error')}")
        
        # Prepare final response
        final_response = {
            "success": True,
            "user_id": user_id,
            "analysis": {
                "content": {
                    "last_post": activity_data["last_post"],
                    "posting_frequency": activity_data["posting_frequency"],
                    "media_distribution": activity_data["media_distribution"]
                }
            },
            "source": "new_analysis"
        }
        logger.debug(f"[DEBUG] Final response being sent to frontend: {json.dumps(final_response, indent=2)}")
        
        return final_response
            
    except Exception as e:
        logger.error(f"[DEBUG] Error in user_analytics for user {user_id}: {str(e)}")
        return {
            "error": f"Error in user analytics: {str(e)}",
            "user_id": user_id
        }