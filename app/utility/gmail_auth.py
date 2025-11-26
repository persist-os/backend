# Written by Paing + Aria

import os
import logging
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from app.config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GMAIL_SCOPES,
    BACKEND_URL
)
from app.convex_toolkit import ConvexToolkit
from typing import Dict, Optional

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

convex_toolkit = ConvexToolkit()

# Use environment variable if available, otherwise construct from BACKEND_URL
GMAIL_REDIRECT_URI = os.getenv("GMAIL_REDIRECT_URI") or f"{BACKEND_URL.rstrip('/')}/gmail/oauth/callback"
logger.info(f"Using GMAIL_REDIRECT_URI: {GMAIL_REDIRECT_URI}")

def create_oauth_flow(redirect_uri: str = None) -> Flow:
    """
    Creates an OAuth2 flow for Gmail API authentication.
    
    Args:
        redirect_uri: Optional custom redirect URI to use
        
    Returns:
        Flow: The OAuth2 flow object
    """
    if redirect_uri is None:
        redirect_uri = GMAIL_REDIRECT_URI
        
    client_config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri]
        }
    }
    
    return Flow.from_client_config(
        client_config,
        scopes=GMAIL_SCOPES,
        redirect_uri=redirect_uri
    )

def get_auth_url(redirect_uri: str = None, user_id: str = None, return_url: str = None) -> str:
    """
    Generates the authorization URL for Gmail API.
    
    CRITICAL: Does NOT use `include_granted_scopes='true'` to prevent scope merging.
    Google OAuth will merge ALL previously granted scopes for this OAuth client if
    `include_granted_scopes` is enabled, causing scope mismatches when only Gmail
    scopes are requested but YouTube scopes were previously granted.
    
    Args:
        redirect_uri: Optional custom redirect URI to use
        user_id: Optional user ID to encode in state parameter for CSRF protection
        return_url: Optional URL to redirect to after successful OAuth (encoded in state)
        
    Returns:
        str: The authorization URL
    """
    import base64
    import json
    
    flow = create_oauth_flow(redirect_uri)
    
    # Encode user_id and return_url in state parameter for CSRF protection and redirect tracking
    state = None
    if user_id or return_url:
        state_data = {}
        if user_id:
            state_data["userId"] = user_id
        if return_url:
            state_data["returnUrl"] = return_url
        state = base64.b64encode(json.dumps(state_data).encode()).decode()
    
    auth_url, state_returned = flow.authorization_url(
        access_type='offline',
        prompt='consent',
        state=state
    )
    
    return auth_url

def exchange_code_for_tokens(code: str, redirect_uri: str = None) -> Credentials:
    """
    Exchanges authorization code for tokens using the provided redirect_uri.
    The redirect_uri must match EXACTLY what was used in the initial authorization request, or Google will reject the request.
    
    Args:
        code: The authorization code to exchange
        redirect_uri: Optional custom redirect URI to use (must match the original auth request)
        
    Returns:
        Credentials: The OAuth2 credentials object
    """
    if redirect_uri is None:
        redirect_uri = GMAIL_REDIRECT_URI
    logger.info(f"[exchange_code_for_tokens] Using redirect_uri: {redirect_uri}")
    flow = create_oauth_flow()
    flow.redirect_uri = redirect_uri
    try:
        flow.fetch_token(code=code)
    except Exception as e:
        logger.error(f"[exchange_code_for_tokens] Token exchange failed. redirect_uri={redirect_uri}, code={code}, error={e}")
        raise RuntimeError(f"OAuth token exchange failed. This is often due to a missing or mismatched redirect_uri. Details: {str(e)} | redirect_uri used: {redirect_uri}")
    return flow.credentials

def get_credentials_from_tokens(access_token: str, refresh_token: str) -> Credentials:
    """
    Creates credentials from tokens stored in Convex.
    
    Args:
        access_token: The access token from Convex
        refresh_token: The refresh token from Convex
        
    Returns:
        Credentials: The OAuth2 credentials object
    """
    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        scopes=GMAIL_SCOPES
    )

def build_gmail_service(credentials: Credentials):
    """
    Builds a Gmail API service object.
    
    Args:
        credentials: The OAuth2 credentials object
        
    Returns:
        The Gmail API service object
    """
    return build('gmail', 'v1', credentials=credentials) 