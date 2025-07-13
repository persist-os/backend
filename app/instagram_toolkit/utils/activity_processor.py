"""
Instagram Activity Data Processor

This module contains utility functions for processing Instagram posts data
into activity analysis data for tracking and analytics.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


def fix_timezone_format(date_str: str) -> str:
    """
    Fix timezone format for datetime parsing.
    
    Args:
        date_str: Date string that may have various timezone formats
        
    Returns:
        Date string with standardized timezone format
    """
    if not date_str:
        return date_str
    
    if date_str.endswith('Z'):
        return date_str.replace('Z', '+00:00')
    # Handle Instagram's +0000 format and convert to +00:00
    if date_str.endswith('+0000'):
        return date_str.replace('+0000', '+00:00')
    if date_str.endswith('-0000'):
        return date_str.replace('-0000', '+00:00')
    return date_str


def format_time_ago(td: timedelta) -> str:
    """
    Format timedelta to human readable string.
    
    Args:
        td: Timedelta object
        
    Returns:
        Human readable time ago string
    """
    days = td.days
    if days == 0:
        hours = td.seconds // 3600
        if hours == 0:
            minutes = td.seconds // 60
            return f"{minutes} minutes ago" if minutes > 1 else "1 minute ago"
        return f"{hours} hours ago" if hours > 1 else "1 hour ago"
    elif days == 1:
        return "1 day ago"
    elif days < 7:
        return f"{days} days ago"
    elif days < 30:
        weeks = days // 7
        return f"{weeks} weeks ago" if weeks > 1 else "1 week ago"
    elif days < 365:
        months = days // 30
        return f"{months} months ago" if months > 1 else "1 month ago"
    else:
        years = days // 365
        return f"{years} years ago" if years > 1 else "1 year ago"


def process_instagram_activity_data(posts: List[Dict[str, Any]], user_id: str) -> Dict[str, Any]:
    """
    Process Instagram posts data into activity analysis data.
    
    Args:
        posts: List of Instagram post data
        user_id: User ID for logging
        
    Returns:
        Processed activity data with last post, posting frequency, and media distribution
    """
    logger.info(f"Processing {len(posts)} posts into activity data for user {user_id}")
    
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
    
    # Track post type counts
    post_type_counts = {
        "regular_post": 0,
        "carousel": 0,
        "reel": 0,
        "story": 0
    }
    
    for media in posts:
        # Fix timezone format using our helper function
        timestamp_str = fix_timezone_format(media['timestamp'])
        timestamp = datetime.fromisoformat(timestamp_str)
        
        # Ensure timestamp is timezone-aware
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        
        # Track last post dates by type and count posts
        media_type = media['media_type']
        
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
    if len(posts) > 1:
        timestamps = [datetime.fromisoformat(fix_timezone_format(m['timestamp'])) for m in posts]
        timestamps.sort()
        total_days = (timestamps[-1] - timestamps[0]).days
        if total_days > 0:
            activity_data['posting_frequency']['average_days_between_posts'] = str(round(total_days / (len(timestamps) - 1), 1))
    
    activity_data['posting_frequency']['has_recent_posts'] = len(recent_posts) > 0
    
    # Calculate media distribution percentages
    total_posts = sum(post_type_counts.values())
    
    if total_posts > 0:
        activity_data['media_distribution'] = {
            k: f"{(v/total_posts)*100:.0f}%" 
            for k, v in post_type_counts.items()
        }
    
    logger.info(f"Processed activity data for user {user_id}: {len(posts)} posts, {len(recent_posts)} recent posts")
    
    return activity_data 