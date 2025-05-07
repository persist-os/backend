import logging
from typing import Any, Dict
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from app.config import GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, YOUTUBE_SCOPES, BACKEND_URL

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

YOUTUBE_REDIRECT_URI = f"{BACKEND_URL.rstrip('/')}/youtube/oauth/callback"

def create_youtube_oauth_flow() -> Flow:
    """
    Creates an OAuth2 flow for YouTube API authentication.
    Returns:
        Flow: The OAuth2 flow object
    """
    client_config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [YOUTUBE_REDIRECT_URI]
        }
    }
    return Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        redirect_uri=YOUTUBE_REDIRECT_URI
    )

def exchange_code_for_youtube_tokens(code: str, redirect_uri: str = None) -> Credentials:
    """
    Exchanges authorization code for tokens using the provided redirect_uri.
    The redirect_uri must match EXACTLY what was used in the initial authorization request, or Google will reject the request.
    Logs the redirect_uri for debugging.
    """
    if redirect_uri is None:
        redirect_uri = YOUTUBE_REDIRECT_URI
    logger.info(f"[exchange_code_for_youtube_tokens] Using redirect_uri: {redirect_uri}")
    flow = create_youtube_oauth_flow()
    flow.redirect_uri = redirect_uri
    try:
        flow.fetch_token(code=code)
    except Exception as e:
        logger.error(f"[exchange_code_for_youtube_tokens] Token exchange failed. redirect_uri={redirect_uri}, code={code}, error={e}")
        raise RuntimeError(f"OAuth token exchange failed. This is often due to a missing or mismatched redirect_uri. Details: {str(e)} | redirect_uri used: {redirect_uri}")
    return flow.credentials