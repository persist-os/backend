"""
YouTube Comments API functions
"""
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, List
from .utils import handle_youtube_api_error

def fetch_comments(credentials, video_id: str, url: str, max_results: int = None) -> dict:
    """
    Fetch and format ALL YouTube comments for a video (paginated, up to API limits), including all replies for each top-level comment.
    Returns a dictionary with formatted comments and metadata.
    """
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        comments = []
        total_comments = 0
        next_page_token = None
        fetched = 0
        while True:
            request = youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                maxResults=100,
                order="relevance",
                pageToken=next_page_token
            )
            response = request.execute()
            for item in response.get("items", []):
                snippet = item["snippet"]
                top_level_comment = snippet["topLevelComment"]
                replies_count = snippet.get("totalReplyCount", 0)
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
                    "replies": 0,
                    "is_reply": False
                }
                # Fetch all replies for this top-level comment if any
                if replies_count > 0:
                    replies = []
                    replies_next_page = None
                    while True:
                        replies_request = youtube.comments().list(
                            part="snippet",
                            parentId=top_level_comment["id"],
                            maxResults=100,
                            pageToken=replies_next_page
                        )
                        replies_response = replies_request.execute()
                        for reply_item in replies_response.get("items", []):
                            reply_snippet = reply_item["snippet"]
                            reply_data = {
                                "id": reply_item["id"],
                                "author": {
                                    "channel_id": reply_snippet.get("authorChannelId", {}).get("value"),
                                    "display_name": reply_snippet.get("authorDisplayName"),
                                    "profile_image": reply_snippet.get("authorProfileImageUrl")
                                },
                                "text": reply_snippet.get("textDisplay"),
                                "published_at": reply_snippet.get("publishedAt"),
                                "likes": reply_snippet.get("likeCount"),
                                "is_reply": True
                            }
                            replies.append(reply_data)
                        replies_next_page = replies_response.get("nextPageToken")
                        if not replies_next_page:
                            break
                    comment_data["replies"] = len(replies)
                    total_comments += len(replies)
                comments.append(comment_data)
                total_comments += 1
                fetched += 1
            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break
            if max_results and fetched >= max_results:
                break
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
