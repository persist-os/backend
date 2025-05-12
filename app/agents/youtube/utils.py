"""
Utility functions for the YouTube agent.

Includes helpers for extracting video IDs from URLs and loading agent prompt templates.
"""
from urllib.parse import urlparse, parse_qs
from typing import Optional

def get_video_id_from_url(url: str) -> Optional[str]:
    """
    Extracts the YouTube video ID from a variety of supported URL formats.

    Args:
        url (str): The YouTube video URL (supports standard, embed, shorts, and youtu.be links).

    Returns:
        Optional[str]: The extracted video ID, or None if parsing fails or the URL format is unsupported.

    Handles edge cases and malformed URLs gracefully. Returns None on error or unrecognized format.
    """
    try:
        parsed_url = urlparse(url)
        if parsed_url.hostname in ("www.youtube.com", "youtube.com", "m.youtube.com"):
            if parsed_url.path == "/watch":
                query_params = parse_qs(parsed_url.query)
                return query_params.get("v", [None])[0]
            elif parsed_url.path.startswith("/embed/"):
                return parsed_url.path.split("/embed/")[1].split("?")[0]
            elif parsed_url.path.startswith("/v/"):
                return parsed_url.path.split("/v/")[1].split("?")[0]
            elif parsed_url.path.startswith("/shorts/"):
                return parsed_url.path.split("/shorts/")[1].split("?")[0]
        elif parsed_url.hostname == "youtu.be":
            return parsed_url.path[1:].split("?")[0]
    except Exception:
        pass
    return None
