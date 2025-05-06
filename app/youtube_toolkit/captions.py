"""
YouTube Captions API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any
from .utils import handle_youtube_api_error

def fetch_captions(credentials, video_id: str, url: str) -> str:
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        list_request = youtube.captions().list(
            part="snippet",
            videoId=video_id
        )
        captions_response = list_request.execute()
        captions_list = []
        for item in captions_response.get("items", []):
            snippet = item.get("snippet", {})
            language = snippet.get("language", "unknown")
            name = snippet.get("name", "(no name)")
            captions_list.append(f"{name} [{language}]")
        if not captions_list:
            return f"No captions found for video {url}."
        return f"Available captions for {url}:\n" + "\n".join(captions_list)
    except HttpError as e:
        return handle_youtube_api_error(e, url, "captions")
    except Exception as e:
        logger.error(f"Error fetching captions for {url}: {str(e)}")
        return f"Error fetching captions: {str(e)}"
