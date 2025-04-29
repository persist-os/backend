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


"""
Prompt loading utilities for the YouTube agent.

Loads required prompt templates from disk for agent initialization. Raises if any required prompt is missing.
"""
from app.utility.util_functions import load_prompt
from typing import Dict

PROMPT_DIR = "youtube"
REQUIRED_PROMPTS = ["description", "instructions"]

def load_youtube_prompts() -> Dict[str, str]:
    """
    Loads the description and instruction prompt templates for the YouTube agent from disk.

    Returns:
        Dict[str, str]: Dictionary mapping prompt names to their string contents.

    Raises:
        FileNotFoundError: If any required prompt file is missing.

    All required prompts are loaded from the PROMPT_DIR directory. If any prompt is missing, an exception is raised.
    """
    prompts = {}
    for prompt_name in REQUIRED_PROMPTS:
        prompt_path_id = f"{PROMPT_DIR}/{prompt_name}"
        prompts[prompt_name] = load_prompt(prompt_path_id)
    return prompts
