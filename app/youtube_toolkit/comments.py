"""
YouTube Comments API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, List
from .utils import format_comments, handle_youtube_api_error

def fetch_comments(credentials, video_id: str, url: str, max_results: int = 30) -> str:
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        request = youtube.commentThreads().list(
            part="snippet",
            videoId=video_id,
            maxResults=min(max_results, 100),
            order="relevance"
        )
        response = request.execute()
        comments_list = format_comments(response)
        if not comments_list:
            return f"No comments found for video {url} (or comments are disabled)."
        result_str = f"Found {len(comments_list)} comments for video {url}\n\n"
        result_str += "\n".join(comments_list)
        return result_str
    except HttpError as e:
        return handle_youtube_api_error(e, url, "comments")
    except Exception as e:
        logger.error(f"Error getting YouTube comments for {url}: {str(e)}")
        return f"Error fetching comments: {str(e)}"
