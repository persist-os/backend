from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from app.config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GMAIL_REDIRECT_URI,
    GMAIL_SCOPES
)
from app.convex_toolkit import ConvexToolkit
from typing import Dict, Optional

convex_toolkit = ConvexToolkit()

def create_oauth_flow() -> Flow:
    """
    Creates an OAuth2 flow for Gmail API authentication.
    
    Returns:
        Flow: The OAuth2 flow object
    """
    client_config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GMAIL_REDIRECT_URI]
        }
    }
    
    return Flow.from_client_config(
        client_config,
        scopes=GMAIL_SCOPES,
        redirect_uri=GMAIL_REDIRECT_URI
    )

def get_auth_url() -> str:
    """
    Generates the authorization URL for Gmail API.
    
    Returns:
        str: The authorization URL
    """
    flow = create_oauth_flow()
    return flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )[0]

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