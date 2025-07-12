"""
YouTube Channel and Video Fetching API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, List, Dict
from .utils import handle_youtube_api_error
from .captions import fetch_captions
from .comments import fetch_comments
import math

def fetch_youtube_profile(credentials) -> Any:
    try:
        youtube = build('youtube', 'v3', credentials=credentials)
        request = youtube.channels().list(part='snippet,statistics', mine=True)
        response = request.execute()
        return response['items'][0] if response.get('items') else None
    except Exception as e:
        logger.error(f"Error fetching YouTube channel profile: {e}")
        return None

def _format_video_data(video: dict) -> dict:
    """Format raw YouTube video data into a more user-friendly structure."""
    video_url = f"https://www.youtube.com/watch?v={video['id']}"
    
    # Format thumbnails
    thumbnails = video['snippet']['thumbnails']
    formatted_thumbnails = {
        'default': thumbnails['default']['url'],
        'medium': thumbnails['medium']['url'],
        'high': thumbnails['high']['url'],
        'standard': thumbnails.get('standard', {}).get('url'),
        'maxres': thumbnails.get('maxres', {}).get('url')
    }
    
    # Format statistics
    stats = video['statistics']
    formatted_stats = {
        'views': int(stats['viewCount']),
        'likes': int(stats['likeCount']),
        'dislikes': int(stats.get('dislikeCount', '0')),
        'comments': int(stats.get('commentCount', '0'))
    }
    
    # Format content details
    content_details = video['contentDetails']
    formatted_content = {
        'duration': content_details['duration'],
        'definition': content_details['definition'],
        'dimension': content_details['dimension'],
        'has_captions': content_details.get('caption') == 'true',
        'is_live': content_details.get('liveBroadcastContent') == 'live'
    }
    
    # Format basic info
    snippet = video['snippet']
    formatted_snippet = {
        'title': snippet['title'],
        'description': snippet['description'],
        'published_at': snippet['publishedAt'],
        'channel': {
            'id': snippet['channelId'],
            'title': snippet['channelTitle']
        },
        'tags': snippet.get('tags', []),
        'thumbnails': formatted_thumbnails
    }
    
    return {
        'id': video['id'],
        'url': video_url,
        'snippet': formatted_snippet,
        'statistics': formatted_stats,
        'content_details': formatted_content,
        'status': video['status']
    }

def fetch_all_channel_videos(credentials, user_id: str, max_results: int = 10, include_captions: bool = True, include_comments: bool = True, comments_per_video: int = 30, is_refresh: bool = False, existing_videos: dict = None) -> dict:
    """
    Fetch all videos for a channel using playlistItems.list for quota efficiency.
    Captions are fetched if and only if they haven't been fetched before (applies to both initial fetch and refresh).
    Returns a dict with videos only.
    
    QUOTA SAFEGUARD: Enforces maximum of 10 videos per user to prevent API quota abuse.
    """
    # QUOTA SAFEGUARD: Enforce maximum 10 videos per user
    ABSOLUTE_MAX_VIDEOS = 10
    if max_results is None or max_results > ABSOLUTE_MAX_VIDEOS:
        max_results = ABSOLUTE_MAX_VIDEOS
        logger.warning(f"max_results capped at {ABSOLUTE_MAX_VIDEOS} for quota protection (user_id={user_id})")
    
    try:
        logger.info(f"Fetching YouTube channel videos for user_id={user_id}, max_results={max_results}, is_refresh={is_refresh}")
        youtube = build("youtube", "v3", credentials=credentials)

        # Step 1: Get channel ID and uploads playlist ID
        channel_response = youtube.channels().list(
            part="id,contentDetails",
            mine=True
        ).execute()
        items = channel_response.get("items", [])
        if not items:
            logger.error("No channel found for the authenticated user.")
            return {"error": "No channel found for the authenticated user."}
        channel_id = items[0]["id"]
        uploads_playlist_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        logger.info(f"Found channel ID: {channel_id}, uploads playlist: {uploads_playlist_id}")

        # Step 2: Use playlistItems.list to get all video IDs
        video_ids = []
        next_page_token = None
        fetched = 0
        while True:
            to_fetch = min(50, (max_results - fetched) if max_results else 50)
            playlist_request = youtube.playlistItems().list(
                part="contentDetails",
                playlistId=uploads_playlist_id,
                maxResults=to_fetch,
                pageToken=next_page_token
            )
            playlist_response = playlist_request.execute()
            for item in playlist_response.get("items", []):
                video_id = item["contentDetails"]["videoId"]
                video_ids.append(video_id)
                fetched += 1
                if max_results and fetched >= max_results:
                    break
            next_page_token = playlist_response.get("nextPageToken")
            if not next_page_token or (max_results and fetched >= max_results):
                break
        logger.info(f"Retrieved {len(video_ids)} video IDs from playlistItems.list")
        if not video_ids:
            logger.info("No videos found in uploads playlist.")
            return {"videos": []}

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
        logger.info(f"Retrieved metadata for {len(videos_metadata)} videos")

        # Step 4: Format and enhance each video
        enhanced_videos = []
        existing_videos = existing_videos or {}
        for video in videos_metadata:
            video_id = video.get("id")
            video_url = f"https://www.youtube.com/watch?v={video_id}"
            formatted_video = _format_video_data(video)

            # Check if captions need to be fetched
            video_has_captions = (
                existing_videos and 
                video_id in existing_videos and 
                existing_videos[video_id].get("captions") and
                existing_videos[video_id]["captions"].get("status") == "success"
            )
            
            should_fetch_captions = include_captions and not video_has_captions
            
            if should_fetch_captions:
                logger.info(f"Fetching captions for video ID: {video_id} (is_refresh={is_refresh})")
                captions_data = fetch_captions(credentials, video_id, video_url)
                formatted_video["captions"] = captions_data
            elif video_has_captions:
                logger.info(f"Using existing captions for video ID: {video_id}")
                formatted_video["captions"] = existing_videos[video_id]["captions"]
            elif include_captions:
                logger.info(f"Captions requested but not available for video ID: {video_id}")
                formatted_video["captions"] = {
                    "video_url": video_url,
                    "status": "not_available",
                    "message": "Captions not available for this video"
                }

            # Handle comments - only fetch if not a refresh (to save quota)
            if not is_refresh and include_comments:
                logger.info(f"Fetching comments for video ID: {video_id}")
                comments_data = fetch_comments(credentials, video_id, video_url, max_results=comments_per_video)
                formatted_video["comments"] = comments_data
            elif is_refresh and existing_videos and video_id in existing_videos and existing_videos[video_id].get("comments"):
                # Reuse existing comments during refresh to save quota
                logger.info(f"Reusing existing comments for video ID: {video_id} (refresh mode)")
                formatted_video["comments"] = existing_videos[video_id]["comments"]
            elif existing_videos and video_id in existing_videos and existing_videos[video_id].get("comments"):
                formatted_video["comments"] = existing_videos[video_id]["comments"]

            enhanced_videos.append(formatted_video)

        return {"videos": enhanced_videos}
    except HttpError as e:
        return {"error": handle_youtube_api_error(e, "channel", "videos")}
    except Exception as e:
        logger.error(f"Error fetching channel videos: {str(e)}")
        return {"error": f"Error fetching channel videos: {str(e)}"}
