"""
Gmail Tools Helper - Initialize GmailTools for a user.

Matches test file pattern: test_gmail_tools_isolated.py
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)


async def get_gmail_tools_for_user(user_id: str):
    """
    Get GmailTools instance for a user using their Convex tokens.
    
    Matches test file pattern exactly:
    1. Fetch tokens from Convex
    2. Create credentials from tokens
    3. Initialize GmailTools with credentials
    
    Args:
        user_id: User ID to fetch tokens for
        
    Returns:
        GmailTools instance if tokens found, None otherwise
    """
    try:
        from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
        from app.gmail_toolkit.credentials import create_credentials_from_tokens
        from agno.tools.gmail import GmailTools
        
        # Fetch tokens from Convex (matches test file pattern)
        tokens, error = await get_validated_gmail_tokens(user_id)
        
        if not tokens or error:
            logger.debug(f"[get_gmail_tools] No tokens found for user {user_id}: {error}")
            return None
        
        # Create credentials from tokens (matches test file pattern)
        credentials = create_credentials_from_tokens(tokens)
        
        # Initialize GmailTools with credentials (matches test file pattern: GmailTools(creds=credentials))
        gmail_tools = GmailTools(creds=credentials)
        
        logger.info(f"[get_gmail_tools] ✅ Initialized GmailTools for user {user_id}")
        return gmail_tools
        
    except Exception as e:
        logger.warning(f"[get_gmail_tools] Failed to initialize GmailTools for user {user_id}: {e}", exc_info=True)
        return None

