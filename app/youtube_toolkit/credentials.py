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
from app.config import YOUTUBE_SCOPES

def rebuild_google_credentials(creds_dict):
    """
    Rebuild a google.oauth2.credentials.Credentials object from a dictionary of token data.
    Always use YOUTUBE_SCOPES from config.py for the scopes argument.
    """
    return Credentials(
        token=creds_dict["access_token"],
        refresh_token=creds_dict.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ.get("GOOGLE_CLIENT_ID"),
        client_secret=os.environ.get("GOOGLE_CLIENT_SECRET"),
        scopes=YOUTUBE_SCOPES
    )


async def get_youtube_credentials(user_id: str) -> Credentials:
    """
    Async: Retrieves authenticated YouTube API credentials for a given user. Fetches OAuth tokens stored in Convex for the specified user_id and constructs a google.oauth2.credentials.Credentials object. If the access token is missing or invalid but a refresh token is available, attempts to refresh and persist the new token.
    """
    logger.info(f"Attempting to get YouTube token for user {user_id} from Convex.")
    try:
        token_response = await get_youtube_token(user_id)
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

    data = token_response.get("data", {})
    tokens = data.get("tokens")
    if not tokens or not isinstance(tokens, list) or len(tokens) == 0:
        logger.error(f"No tokens found in Convex response for user {user_id}. Response: {token_response}")
        raise ValueError(f"No YouTube tokens found for user {user_id}.")

    # Use the first token (or add logic here to select the most recent/valid one)
    token_data = tokens[0]

    access_token = token_data.get("accessToken")
    refresh_token = token_data.get("refreshToken")
    youtube_id = token_data.get("userId")
    username = token_data.get("username")  # username may not be present in the token; adjust as needed

    # Use environment variables for OAuth client info, fallback to get_credentials if needed
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    if not client_id or not client_secret:
        try:
            # Try to get from service account (if your system supports this for OAuth2 clients)
            gcloud_creds = get_gcloud_credentials()
            client_id = getattr(gcloud_creds, 'client_id', None) or client_id
            client_secret = getattr(gcloud_creds, 'client_secret', None) or client_secret
        except Exception as e:
            logger.error(f"Could not load Google Cloud credentials: {e}")
    if not client_id or not client_secret:
        logger.error("GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET environment variables are not set and could not be loaded from Google credentials.")
        raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables must be set.")

    credentials = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=YOUTUBE_SCOPES
    )

    # If access_token is missing or expired, try to refresh
    if not access_token or credentials.expired:
        logger.warning(f"Access token missing or expired for user {user_id}. Attempting refresh...")
        if not refresh_token:
            logger.error(f"No refresh token available for user {user_id}. Cannot refresh.")
            raise ValueError(f"No refresh token available for user {user_id}.")
        try:
            request = Request()
            # Ensure correct scopes are set before refresh
            credentials = Credentials(
                token=access_token,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=client_id,
                client_secret=client_secret,
                scopes=YOUTUBE_SCOPES
            )
            logger.info(f"Refreshing YouTube token for user {user_id} with scopes: {YOUTUBE_SCOPES}")
            credentials.refresh(request)
            logger.info(f"Successfully refreshed access token for user {user_id}. New scopes: {credentials.scopes}")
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
