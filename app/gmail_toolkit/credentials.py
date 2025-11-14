"""
Gmail credential management utilities.

Handles constructing Google API credentials from validated OAuth tokens.
Uses token_handler.py for token fetching and validation to avoid duplication.
"""

import os
import logging
from google.oauth2.credentials import Credentials
from typing import Dict, Any

from .token_handler import get_validated_gmail_tokens

logger = logging.getLogger(__name__)

# Gmail API scopes
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/userinfo.profile",
    "openid",
    "https://www.googleapis.com/auth/gmail.modify", 
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly"
]


def create_credentials_from_tokens(tokens: Dict[str, Any]) -> Credentials:
    """
    Create Google OAuth2 Credentials from validated token dictionary.
    
    Args:
        tokens: Validated token dictionary with required fields
        
    Returns:
        Google OAuth2 Credentials object
        
    Raises:
        ValueError: If environment variables or tokens are invalid
    """
    # Get OAuth client credentials from environment
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    
    if not client_id or not client_secret:
        raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables must be set.")
    
    # Convert expiry_date (Unix timestamp) to datetime if present
    # CRITICAL: Credentials object needs expiry to know if token is still valid
    # IMPORTANT: Google's library expects timezone-naive UTC datetime (not timezone-aware)
    expiry = None
    expiry_date = tokens.get("expiry_date")
    if expiry_date:
        from datetime import datetime, timezone
        if isinstance(expiry_date, (int, float)):
            # Unix timestamp (seconds) -> timezone-aware datetime -> timezone-naive UTC
            # Google's library expects timezone-naive datetime (assumes UTC)
            expiry_aware = datetime.fromtimestamp(expiry_date, tz=timezone.utc)
            expiry = expiry_aware.replace(tzinfo=None)  # Remove timezone info (assumes UTC)
        elif isinstance(expiry_date, str):
            # Try to parse ISO format string
            try:
                expiry_aware = datetime.fromisoformat(expiry_date.replace('Z', '+00:00'))
                expiry = expiry_aware.replace(tzinfo=None)  # Remove timezone info (assumes UTC)
            except (ValueError, AttributeError):
                logger.warning(f"Could not parse expiry_date string: {expiry_date}")
    
    # Use scopes from tokens if available, otherwise use default GMAIL_SCOPES
    scopes = tokens.get("scope", "")
    if scopes:
        # Split space-separated scope string into list
        scopes_list = scopes.split() if isinstance(scopes, str) else scopes
    else:
        scopes_list = GMAIL_SCOPES
    
    # Create credentials object
    credentials = Credentials(
        token=tokens['access_token'],
        refresh_token=tokens['refresh_token'],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=scopes_list,
        expiry=expiry  # Set expiry to prevent 401 errors
    )
    
    logger.debug(f"Created credentials with access token: {tokens['access_token'][:10]}...")
    if expiry:
        logger.debug(f"Credentials expiry: {expiry} (UTC)")
    return credentials


async def get_gmail_credentials(user_id: str) -> Credentials:
    """
    Get authenticated Gmail API credentials for a user.
    
    This is the main entry point for obtaining Gmail credentials. It:
    1. Fetches and validates tokens using token_handler
    2. Creates Google Credentials object
    
    Args:
        user_id: The user's ID
        
    Returns:
        Google OAuth2 Credentials object
        
    Raises:
        ValueError: If tokens are invalid or credentials cannot be created
    """
    logger.info(f"Getting Gmail credentials for user {user_id}")
    
    # Get validated tokens using the token handler
    tokens, error_msg = await get_validated_gmail_tokens(user_id)
    if error_msg:
        logger.error(f"Failed to get valid tokens for user {user_id}: {error_msg}")
        raise ValueError(f"Cannot create credentials: {error_msg}")
    
    # Create and return credentials
    try:
        credentials = create_credentials_from_tokens(tokens)
        logger.info(f"Successfully created credentials for user {user_id}")
        return credentials
    except Exception as e:
        logger.exception(f"Failed to create credentials for user {user_id}: {e}")
        raise ValueError(f"Error creating Gmail credentials: {e}")
