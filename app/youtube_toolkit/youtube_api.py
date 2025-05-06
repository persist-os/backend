"""
YouTube API wrappers for comments, captions, statistics, and analytics.
Each function takes credentials and video ID, and returns data or error strings.
"""
import json
from datetime import datetime, timezone
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, Dict, Optional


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
        comments_list = []
        for item in response.get("items", []):
            comment_snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
            author = comment_snippet.get("authorDisplayName", "Anonymous")
            text = comment_snippet.get("textDisplay", "")
            comments_list.append(f"{author}: {text}")
        if not comments_list:
            return f"No comments found for video {url} (or comments are disabled)."
        result_str = f"Found {len(comments_list)} comments for video {url}\n\n"
        result_str += "\n".join(comments_list)
        return result_str
    except HttpError as e:
        error_details = json.loads(e.content.decode())
        error_message = error_details.get("error", {}).get("message", str(e))
        logger.error(f"API Error getting YouTube comments for {url}: {error_message}")
        return f"Error fetching comments: {error_message}"
    except Exception as e:
        logger.error(f"Error getting YouTube comments for {url}: {str(e)}")
        return f"Error fetching comments: {str(e)}"

def fetch_captions(credentials, video_id: str, url: str) -> str:
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        list_request = youtube.captions().list(
            part="snippet",
            videoId=video_id
        )
        list_response = list_request.execute()
        caption_id = None
        caption_lang = None
        items = list_response.get("items", [])
        for item in items:
            lang = item.get("snippet", {}).get("language")
            if lang == "en":
                caption_id = item.get("id")
                caption_lang = lang
                break
        if not caption_id and items:
            first_item = items[0]
            caption_id = first_item.get("id")
            caption_lang = first_item.get("snippet", {}).get("language", "unknown")
        if not caption_id:
            return f"No captions found for video {url}"
        download_request = youtube.captions().download(
            id=caption_id,
            tfmt="srt"
        )
        caption_content = download_request.execute()
        if isinstance(caption_content, bytes):
            caption_content = caption_content.decode('utf-8')
        return f"Captions for video {url} (Language: {caption_lang}, Format: SRT):\n\n{caption_content}"
    except HttpError as e:
        error_details = json.loads(e.content.decode())
        error_message = error_details.get("error", {}).get("message", str(e))
        if "captions are disabled" in error_message.lower():
            return f"Captions are disabled for video {url}"
        logger.error(f"API Error getting YouTube captions for {url}: {error_message}")
        return f"Error fetching captions: {error_message}"
    except Exception as e:
        logger.error(f"Error getting YouTube captions for {url}: {str(e)}")
        return f"Error fetching captions: {str(e)}"

def fetch_video_analytics(credentials, video_id: str, url: str, user_id: str) -> str:
    try:
        youtube_analytics = build("youtubeAnalytics", "v2", credentials=credentials)
        start_date = "2005-02-14"
        end_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        metrics = "views,comments,likes,dislikes,shares,estimatedMinutesWatched,averageViewDuration"
        request = youtube_analytics.reports().query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            metrics=metrics,
            filters=f"video=={video_id}"
        )
        response = request.execute()
        result_str = f"Analytics for video {url} (Lifetime):\n\n"
        headers = [header['name'] for header in response.get('columnHeaders', [])]
        rows = response.get('rows', [])
        if not rows:
            return (f"No analytics data found for video {url}. "
                    f"Possible reasons: video has no views, data is still processing, "
                    f"or the authenticated user ({user_id}) lacks permissions "
                    f"for this video's analytics.")
        data_row = rows[0]
        analytics_data = dict(zip(headers, data_row))
        result_str += f"- Views: {analytics_data.get('views', 'N/A')}\n"
        result_str += f"- Likes: {analytics_data.get('likes', 'N/A')}\n"
        result_str += f"- Dislikes: {analytics_data.get('dislikes', 'N/A')}\n"
        result_str += f"- Comments: {analytics_data.get('comments', 'N/A')}\n"
        result_str += f"- Shares: {analytics_data.get('shares', 'N/A')}\n"
        result_str += f"- Estimated Minutes Watched: {analytics_data.get('estimatedMinutesWatched', 'N/A')}\n"
        avg_duration_sec = analytics_data.get('averageViewDuration', 0)
        avg_duration_min_sec = f"{int(avg_duration_sec // 60)}:{int(avg_duration_sec % 60):02d}" if avg_duration_sec else "N/A"
        result_str += f"- Average View Duration: {avg_duration_min_sec}\n"
        return result_str
    except HttpError as e:
        error_details = json.loads(e.content.decode())
        error_message = error_details.get("error", {}).get("message", str(e))
        status_code = e.resp.status
        if status_code == 403:
            error_message = (f"Permission denied (403). Ensure user {user_id} granted the "
                             f"'yt-analytics.readonly' scope and has access to this video's analytics. "
                             f"Original error: {error_message}")
        elif status_code == 400 and "channel==MINE" in error_message:
            error_message = (f"Bad Request (400). Often indicates the authenticated user ({user_id}) "
                             f"does not own the channel associated with the video. "
                             f"Original error: {error_message}")
        else:
            error_message = f"API Error ({status_code}): {error_message}"
        logger.error(f"Error getting YouTube analytics for {url}: {error_message}")
        return f"Error fetching analytics: {error_message}"
    except Exception as e:
        logger.error(f"Error getting YouTube analytics for {url}: {str(e)}")
        return f"Error fetching analytics: {str(e)}"

def fetch_public_video_stats(credentials, video_id: str, url: str) -> str:
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        request = youtube.videos().list(
            part="statistics,snippet",
            id=video_id
        )
        response = request.execute()
        items = response.get("items", [])
        if not items:
            return f"Error: Video not found or unavailable (ID: {video_id})"
        video_item = items[0]
        stats = video_item.get("statistics", {})
        snippet = video_item.get("snippet", {})
        title = snippet.get("title", "N/A")
        result_str = f"Public Stats for video '{title}' ({url}):\n\n"
        result_str += f"- View Count: {stats.get('viewCount', 'N/A')}\n"
        result_str += f"- Like Count: {stats.get('likeCount', 'N/A (or hidden)')}\n"
        result_str += f"- Comment Count: {stats.get('commentCount', 'N/A (or disabled)')}\n"
        return result_str
    except HttpError as e:
        error_details = json.loads(e.content.decode())
        error_message = error_details.get("error", {}).get("message", str(e))
        logger.error(f"API Error getting YouTube public video stats for {url}: {error_message}")
        return f"Error fetching public video stats: {error_message}"
    except Exception as e:
        logger.error(f"Error getting YouTube public video stats for {url}: {str(e)}")
        return f"Error fetching public video stats: {str(e)}"

from typing import List, Union

def fetch_all_channel_videos(credentials, user_id: str, max_results: int = 50) -> Union[List[str], str]:
    """
    Fetch all video URLs from a user's channel by paginating through the uploads playlist.
    Returns a list of YouTube video URLs, or an error string on failure.
    """
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        # Get uploads playlist ID
        channel_response = youtube.channels().list(
            part="contentDetails",
            id=user_id
        ).execute()
        items = channel_response.get("items", [])
        if not items:
            return f"Error: Channel not found or unavailable (ID: {user_id})"
        upload_playlist_id = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if not upload_playlist_id:
            return f"Error: No upload playlist found for channel (ID: {user_id})"
        # Paginate through all videos in the upload playlist
        video_urls = []
        next_page_token = None
        while True:
            playlist_request = youtube.playlistItems().list(
                part="snippet",
                playlistId=upload_playlist_id,
                maxResults=max_results,
                pageToken=next_page_token
            )
            playlist_response = playlist_request.execute()
            for item in playlist_response.get("items", []):
                video_id = item.get("snippet", {}).get("resourceId", {}).get("videoId")
                if video_id:
                    video_urls.append(f"https://www.youtube.com/watch?v={video_id}")
            next_page_token = playlist_response.get("nextPageToken")
            if not next_page_token:
                break
        return video_urls
    except HttpError as e:
        error_details = json.loads(e.content.decode())
        error_message = error_details.get("error", {}).get("message", str(e))
        logger.error(f"API Error fetching all channel videos for {user_id}: {error_message}")
        return f"Error fetching all channel videos: {error_message}"
    except Exception as e:
        logger.error(f"Error fetching all channel videos for {user_id}: {str(e)}")
        return f"Error fetching all channel videos: {str(e)}"

