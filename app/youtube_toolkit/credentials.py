"""
Credential management for YouTube API access.
Handles fetching and constructing Google API credentials from Convex tokens.
"""
import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from agno.utils.log import logger
from app.convex_toolkit.api.youtube_convex import get_youtube_token, store_youtube_token
from app.utility.google_credentials import get_credentials as get_gcloud_credentials
import os

def rebuild_google_credentials(creds_dict):
    """
    Rebuild a google.oauth2.credentials.Credentials object from a dictionary of token data.
    """
    return Credentials(
        token=creds_dict["access_token"],
        refresh_token=creds_dict.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ.get("GOOGLE_CLIENT_ID"),
        client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
        scopes=creds_dict["scope"].split() if isinstance(creds_dict["scope"], str) else creds_dict["scope"]
    )


def get_youtube_credentials(user_id: str) -> Credentials:
    """
    Retrieves authenticated YouTube API credentials for a given user. Fetches OAuth tokens stored in Convex for the specified user_id and constructs a google.oauth2.credentials.Credentials object. If the access token is missing or invalid but a refresh token is available, attempts to refresh and persist the new token.
    """
    logger.info(f"Attempting to get YouTube token for user {user_id} from Convex.")
    try:
        token_response = get_youtube_token(user_id)
    except Exception as e:
        logger.error(f"Exception occurred during get_youtube_token call for user {user_id}: {e}", exc_info=True)
        raise ValueError(f"Failed to call YouTube token endpoint for user {user_id}: {e}") from e

    logger.debug(f"Received token_response from Convex for user {user_id}: {token_response}")

    if token_response is None:
        logger.error(f"get_youtube_token returned None for user {user_id}. This is unexpected.")
        raise ValueError(f"Received None response when fetching YouTube tokens for user {user_id}.")

    if not token_response.get("success"):
        error_message = token_response.get("message", "Unknown error in Convex response")
        logger.error(f"Failed to get YouTube tokens for user {user_id} from Convex. Response: {token_response}")
        raise ValueError(f"Failed to get YouTube tokens for user {user_id}: {error_message}")

    token_data = token_response.get("data")
    if not token_data or not isinstance(token_data, dict):
        logger.error(f"Invalid or missing 'data' field in successful Convex response for user {user_id}. Response: {token_response}")
        raise ValueError(f"Invalid token data structure received for user {user_id}.")

    access_token = token_data.get("accessToken")
    refresh_token = token_data.get("refreshToken")
    youtube_id = token_data.get("youtubeId")
    username = token_data.get("username")

    # Use environment variables for OAuth client info, fallback to get_credentials if needed
    client_id = os.environ.get("YOUTUBE_CLIENT_ID")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    scopes = [
        "https://www.googleapis.com/auth/youtube.force-ssl",
        "https://www.googleapis.com/auth/yt-analytics.readonly"
    ]
    if not client_id or not client_secret:
        try:
            # Try to get from service account (if your system supports this for OAuth2 clients)
            gcloud_creds = get_gcloud_credentials()
            client_id = getattr(gcloud_creds, 'client_id', None) or client_id
            client_secret = getattr(gcloud_creds, 'client_secret', None) or client_secret
        except Exception as e:
            logger.error(f"Could not load Google Cloud credentials: {e}")
    if not client_id or not client_secret:
        logger.error("YOUTUBE_CLIENT_ID or YOUTUBE_CLIENT_SECRET environment variables are not set and could not be loaded from Google credentials.")
        raise ValueError("YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET environment variables must be set.")

    credentials = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=scopes
    )

    # If access_token is missing or expired, try to refresh
    if not access_token or credentials.expired:
        logger.warning(f"Access token missing or expired for user {user_id}. Attempting refresh...")
        if not refresh_token:
            logger.error(f"No refresh token available for user {user_id}. Cannot refresh.")
            raise ValueError(f"No refresh token available for user {user_id}.")
        try:
            request = Request()
            credentials.refresh(request)
            logger.info(f"Successfully refreshed access token for user {user_id}.")
            # Persist the new access token (and refresh token if rotated) to Convex
            if youtube_id and username:
                save_resp = store_youtube_token(
                    user_id=user_id,
                    access_token=credentials.token,
                    refresh_token=credentials.refresh_token or refresh_token,
                    expires_at=getattr(credentials, 'expiry', None).timestamp() if getattr(credentials, 'expiry', None) else None,
                    token_type=getattr(credentials, 'token_uri', None),
                    scope=credentials.scopes
                )
                if not save_resp.get("success"):
                    logger.warning(f"Failed to persist refreshed token for user {user_id}: {save_resp}")
            else:
                logger.warning(f"youtubeId or username missing in token data; cannot persist refreshed token for user {user_id}.")
        except Exception as e:
            logger.error(f"Failed to refresh access token for user {user_id}: {e}", exc_info=True)
            raise ValueError(f"Failed to refresh access token for user {user_id}: {e}")
    else:
        logger.info(f"Valid access token present for user {user_id}.")

    return credentials
