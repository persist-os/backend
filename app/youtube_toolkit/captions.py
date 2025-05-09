"""
YouTube Captions API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any
from .utils import handle_youtube_api_error

def fetch_captions(credentials, video_id: str, url: str) -> dict:
    """
    Fetch and format YouTube captions for a video.
    Returns a dictionary with a single caption track or an error message.
    """
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        
        # First, get the list of available captions
        list_request = youtube.captions().list(
            part="snippet",
            videoId=video_id
        )
        captions_response = list_request.execute()
        
        caption_track = None
        for item in captions_response.get("items", []):
            snippet = item.get("snippet", {})
            caption_id = item.get("id")
            language = snippet.get("language", "unknown")
            name = snippet.get("name", "(no name)")
            
            # Try to download the caption track
            try:
                download_request = youtube.captions().download(
                    id=caption_id,
                    tfmt="srt"
                )
                caption_text = download_request.execute().decode('utf-8')
                
                caption_track = {
                    'id': caption_id,
                    'name': name,
                    'language': language,
                    'format': 'srt',
                    'text': caption_text
                }
                break  # Only need the first successful caption
                
            except Exception as e:
                logger.warning(f"Could not download caption {caption_id}: {str(e)}")
                caption_track = {
                    'id': caption_id,
                    'name': name,
                    'language': language,
                    'format': 'srt',
                    'text': f"Error downloading caption: {str(e)}"
                }
                break  # Return the first error we encounter
        
        if not caption_track:
            return {
                'video_url': url,
                'status': 'no_captions',
                'message': f"No captions found for video {url}"
            }
        
        return {
            'video_url': url,
            'caption_track': caption_track,
            'status': 'success'
        }
    except HttpError as e:
        error_msg = handle_youtube_api_error(e, url, "captions")
        return {
            'video_url': url,
            'status': 'error',
            'message': error_msg
        }
    except Exception as e:
        logger.error(f"Error fetching captions for {url}: {str(e)}")
        return {
            'video_url': url,
            'status': 'error',
            'message': f"Error fetching captions: {str(e)}"
        }
