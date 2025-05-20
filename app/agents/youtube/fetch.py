"""
Data fetching utilities for the YouTube agent.

Handles retrieval of comments, captions, statistics, and analytics for a given YouTube video, with robust error handling.
"""
from typing import Dict, Any, List
from app.youtube_toolkit import YoutubeToolkit

async def fetch_youtube_data(video_url: str, creds, user_id: str = None, max_comment_results: int = 50) -> (Dict[str, Any], List[str]):
    """
    Fetches comments, captions, public statistics, and analytics for a specified YouTube video using provided Google credentials.

    Args:
        video_url (str): The URL of the YouTube video.
        creds: Google credentials object for API access.
        user_id (str, optional): The user ID (required for toolkit cache).
        max_comment_results (int, optional): Maximum number of comments to fetch. Defaults to 50.

    Returns:
        tuple:
            - data_dict (Dict[str, Any]): Dictionary with keys 'comments', 'captions', 'analytics', and 'public_stats'.
              Each value is either the fetched data or an error message string.
            - fetch_errors (List[str]): List of error messages for any data fetches that failed.

    All fetches are attempted independently. If a fetch fails, the corresponding entry in data_dict contains an error message,
    and the error is also appended to fetch_errors. No exceptions are propagated.
    """
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"[FETCH_DATA] Starting data fetch for video: {video_url}")
    logger.debug(f"[FETCH_DATA] User ID: {user_id}, Max comments: {max_comment_results}")
    if user_id is None:
        raise ValueError("user_id must be provided to cache credentials for toolkit.")
        
    youtube_toolkit = YoutubeToolkit()
    # Patch the toolkit's credential cache to use the provided creds
    youtube_toolkit._credentials_cache[user_id] = creds
    data = {
        "comments": "Error: Data not fetched.",
        "captions": "Error: Data not fetched.",
        "analytics": "Error: Data not fetched.",
        "public_stats": "Error: Data not fetched."
    }
    fetch_errors = []
    
    # Define fetch operations
    fetch_ops = {
        "comments": lambda: youtube_toolkit.get_comments(url=video_url, user_id=user_id, max_results=max_comment_results),
        "captions": lambda: youtube_toolkit.get_captions(url=video_url, user_id=user_id),
        "public_stats": lambda: youtube_toolkit.get_public_video_stats(url=video_url, user_id=user_id),
        "analytics": lambda: youtube_toolkit.get_video_analytics(url=video_url, user_id=user_id)
    }
    
    # Execute all fetch operations
    for key, fetch_func in fetch_ops.items():
        try:
            logger.info(f"[FETCH_DATA] Starting {key} fetch...")
            result = fetch_func()
            
            # If the result is a coroutine, await it
            if hasattr(result, '__await__'):
                result = await result
            
            # Log the result (truncate if too large)
            result_str = str(result)
            log_result = result_str[:500] + '...' if len(result_str) > 500 else result_str
            logger.info(f"[FETCH_DATA] {key} fetch completed. Result: {log_result}")
            
            data[key] = result
            if isinstance(result, str) and result.startswith("Error:"):
                error_msg = f"{key}: {result}"
                logger.error(f"[FETCH_DATA] {error_msg}")
                fetch_errors.append(error_msg)
            else:
                logger.info(f"[FETCH_DATA] Successfully fetched {key}")
                
        except Exception as e:
            import traceback
            error_msg = f"Error: Exception fetching {key}: {str(e)}\n{traceback.format_exc()}"
            logger.error(f"[FETCH_DATA] {error_msg}")
            data[key] = error_msg
            fetch_errors.append(error_msg)
    
    logger.info(f"[FETCH_DATA] Completed all fetches. Success: {len(fetch_ops) - len(fetch_errors)}/{len(fetch_ops)}")
            
    return data, fetch_errors
