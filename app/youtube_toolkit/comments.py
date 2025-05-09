"""
YouTube Comments API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, List
from .utils import format_comments, handle_youtube_api_error

def fetch_comments(credentials, video_id: str, url: str, max_results: int = 30) -> dict:
    """
    Fetch and format YouTube comments for a video.
    Returns a dictionary with formatted comments and metadata.
    """
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        request = youtube.commentThreads().list(
            part="snippet",
            videoId=video_id,
            maxResults=min(max_results, 100),
            order="relevance"
        )
        response = request.execute()
        
        comments = []
        total_comments = 0
        
        for item in response.get("items", []):
            snippet = item["snippet"]
            top_level_comment = snippet["topLevelComment"]
            replies = snippet.get("totalReplyCount", 0)
            
            comment_data = {
                "id": top_level_comment["id"],
                "author": {
                    "channel_id": top_level_comment["snippet"]["authorChannelId"]["value"],
                    "display_name": top_level_comment["snippet"]["authorDisplayName"],
                    "profile_image": top_level_comment["snippet"]["authorProfileImageUrl"]
                },
                "text": top_level_comment["snippet"]["textDisplay"],
                "published_at": top_level_comment["snippet"]["publishedAt"],
                "likes": top_level_comment["snippet"]["likeCount"],
                "replies": replies,
                "is_reply": False
            }
            comments.append(comment_data)
            total_comments += 1 + replies
        
        if not comments:
            return {
                'video_url': url,
                'status': 'no_comments',
                'message': f"No comments found for video {url} (or comments are disabled)."
            }
        
        return {
            'video_url': url,
            'total_comments': total_comments,
            'top_level_comments': len(comments),
            'comments': comments,
            'status': 'success'
        }
    except HttpError as e:
        error_msg = handle_youtube_api_error(e, url, "comments")
        return {
            'video_url': url,
            'status': 'error',
            'message': error_msg
        }
    except Exception as e:
        logger.error(f"Error getting YouTube comments for {url}: {str(e)}")
        return {
            'video_url': url,
            'status': 'error',
            'message': f"Error fetching comments: {str(e)}"
        }
