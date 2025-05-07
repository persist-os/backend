"""
YouTube Analytics and Stats API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any
from .utils import handle_youtube_api_error

def fetch_video_analytics(credentials, video_id: str, url: str, user_id: str) -> Any:
    try:
        youtube_analytics = build("youtubeAnalytics", "v2", credentials=credentials)
        # ... analytics logic here ...
        # Placeholder: return dummy analytics
        return {"video_id": video_id, "analytics": "dummy_analytics"}
    except HttpError as e:
        return handle_youtube_api_error(e, url, "analytics")
    except Exception as e:
        logger.error(f"Error fetching analytics for {url}: {str(e)}")
        return f"Error fetching analytics: {str(e)}"

def fetch_public_video_stats(credentials, video_id: str, url: str) -> Any:
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        request = youtube.videos().list(part="snippet,statistics", id=video_id)
        response = request.execute()
        if not response.get("items"):
            return f"No public stats found for video {url}."
        return response["items"][0]
    except HttpError as e:
        return handle_youtube_api_error(e, url, "public stats")
    except Exception as e:
        logger.error(f"Error fetching public stats for {url}: {str(e)}")
        return f"Error fetching public stats: {str(e)}"
