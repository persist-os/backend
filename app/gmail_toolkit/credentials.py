"""
Credential management for Gmail API access.
Handles fetching and constructing Google API credentials from Convex tokens.
"""
import os
from google.oauth2.credentials import Credentials
from agno.utils.log import logger
from app.convex_toolkit import ConvexToolkit

def get_gmail_credentials(user_id: str) -> Credentials:
    """
    Retrieves authenticated Gmail API credentials for a given user.
    Fetches OAuth tokens stored in Convex for the specified user_id and constructs a google.oauth2.credentials.Credentials object.
    """
    logger.info(f"Attempting to get Gmail token for user {user_id} from Convex.")
    convex_toolkit = ConvexToolkit()
    try:
        token_response = convex_toolkit.get_gmail_token(user_id)
        if isinstance(token_response, str):
            import json
            try:
                token_response = json.loads(token_response)
            except Exception:
                if "404" in token_response or "not found" in token_response.lower():
                    logger.error(f"No Gmail tokens found for user {user_id}. User must connect Gmail first.")
                    raise ValueError("No Gmail tokens found for this user. Please connect Gmail first.")
                logger.error(f"Failed to parse token_response as JSON: {token_response}")
                raise ValueError(f"Failed to parse token_response as JSON: {token_response}")

        if not isinstance(token_response, dict):
            logger.error(f"token_response is not a dict: {token_response}")
            raise ValueError(f"token_response is not a dict: {token_response}")

        if not token_response.get("success"):
            logger.error(f"Failed to get Gmail tokens for user {user_id} from Convex. Response: {token_response}")
            raise ValueError("No Gmail tokens found for this user. Please connect Gmail first.")
        token_data = token_response.get("data")
        if not token_data or not isinstance(token_data, dict):
            logger.error(f"Invalid or missing 'data' field in Convex response for user {user_id}. Response: {token_response}")
            raise ValueError(f"Invalid token data structure received for user {user_id}.")
        access_token = token_data.get("accessToken")
        refresh_token = token_data.get("refreshToken")
        if not access_token:
            logger.error(f"Missing 'accessToken' in Convex response data for user {user_id}. Data: {token_data}")
            raise ValueError(f"Missing accessToken for user {user_id} in Convex response.")
        client_id = os.environ.get("GOOGLE_CLIENT_ID")
        client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
        if not client_id or not client_secret:
            logger.error("GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET environment variables are not set.")
            raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables must be set.")
        try:
            credentials = Credentials(
                token=access_token,
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=client_id,
                client_secret=client_secret,
                scopes=[
                    "https://www.googleapis.com/auth/gmail.readonly",
                    "https://www.googleapis.com/auth/gmail.modify",
                    "https://www.googleapis.com/auth/gmail.send"
                ]
            )
            logger.info(f"Successfully created Credentials object for user {user_id}.")
            return credentials
        except Exception as e:
            logger.error(f"Error creating Credentials object for user {user_id}: {e}", exc_info=True)
            raise ValueError(f"Could not create credentials object: {e}") from e
    except Exception as e:
        logger.error(f"Exception occurred during get_gmail_token call for user {user_id}: {e}", exc_info=True)
        raise
