"""
Shared utilities for YouTube toolkit
"""
import json
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from typing import Any, List

def handle_youtube_api_error(e: HttpError, url: str, context: str) -> str:
    try:
        error_details = json.loads(e.content.decode())
        error_message = error_details.get("error", {}).get("message", str(e))
    except Exception:
        error_message = str(e)
    logger.error(f"API Error getting YouTube {context} for {url}: {error_message}")
    return f"Error fetching {context}: {error_message}"

def format_comments(response: Any) -> List[str]:
    comments_list = []
    for item in response.get("items", []):
        comment_snippet = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
        author = comment_snippet.get("authorDisplayName", "Anonymous")
        text = comment_snippet.get("textDisplay", "")
        comments_list.append(f"{author}: {text}")
    return comments_list
