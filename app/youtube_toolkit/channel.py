"""
YouTube Channel and Video Fetching API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, List
from .utils import handle_youtube_api_error

def fetch_youtube_profile(credentials) -> Any:
    try:
        youtube = build('youtube', 'v3', credentials=credentials)
        request = youtube.channels().list(part='snippet,statistics', mine=True)
        response = request.execute()
        return response['items'][0] if response.get('items') else None
    except Exception as e:
        logger.error(f"Error fetching YouTube channel profile: {e}")
        return None

def fetch_all_channel_videos(credentials, user_id: str, max_results: int = 50) -> Any:
    """
    Fetch all videos for a channel, returning a list of video metadata dicts.
    Args:
        credentials: Google API credentials for the user.
        user_id: The user ID (not used here, but kept for API consistency).
        max_results: Optional cap on total videos to fetch (default 50, set None for all).
    Returns:
        List of video metadata dicts, or error string.
    """
    try:
        youtube = build("youtube", "v3", credentials=credentials)

        # Step 1: Get uploads playlist ID for the channel
        channel_response = youtube.channels().list(
            part="contentDetails",
            mine=True
        ).execute()
        items = channel_response.get("items", [])
        if not items:
            logger.error("No channel found for the authenticated user.")
            return "Error: No channel found for the authenticated user."
        uploads_playlist_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

        # Step 2: Paginate through playlistItems to get all video IDs
        video_ids = []
        next_page_token = None
        fetched = 0
        while True:
            playlist_items_request = youtube.playlistItems().list(
                part="contentDetails",
                playlistId=uploads_playlist_id,
                maxResults=min(50, (max_results - fetched) if max_results else 50),
                pageToken=next_page_token
            )
            playlist_items_response = playlist_items_request.execute()
            for item in playlist_items_response.get("items", []):
                video_id = item["contentDetails"]["videoId"]
                video_ids.append(video_id)
                fetched += 1
                if max_results and fetched >= max_results:
                    break
            next_page_token = playlist_items_response.get("nextPageToken")
            if not next_page_token or (max_results and fetched >= max_results):
                break

        if not video_ids:
            logger.info("No videos found in uploads playlist.")
            return []

        # Step 3: Fetch video metadata in batches of 50
        videos_metadata = []
        for i in range(0, len(video_ids), 50):
            batch_ids = video_ids[i:i+50]
            videos_request = youtube.videos().list(
                part="snippet,statistics,contentDetails,status",
                id=",".join(batch_ids)
            )
            videos_response = videos_request.execute()
            videos_metadata.extend(videos_response.get("items", []))

        return videos_metadata
    except HttpError as e:
        return handle_youtube_api_error(e, "channel", "videos")
    except Exception as e:
        logger.error(f"Error fetching channel videos: {str(e)}")
        return f"Error fetching channel videos: {str(e)}"
