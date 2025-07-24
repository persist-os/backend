"""
Gmail Token Handling - Pure token processing utilities.

This module provides focused token management functionality:
- Normalizes tokens from Convex (camelCase to snake_case)
- Validates token completeness and structure
- Fetches tokens with proper error handling
- No credential creation (delegated to credentials.py)

Follows main.md architecture patterns:
- Single responsibility (only handles tokens)
- Clear separation from credential creation
- Reusable utility functions
- Proper error handling and validation
"""

import logging
from typing import Dict, Any, Optional, Tuple
from app.convex_toolkit.api.gmail_convex import get_gmail_token

logger = logging.getLogger(__name__)


def normalize_gmail_tokens(tokens: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize Gmail tokens from Convex format to expected snake_case format.
    
    Args:
        tokens: Raw token data from Convex (may be camelCase or snake_case)
        
    Returns:
        Normalized token dictionary with snake_case keys
    """
    if not tokens:
        return {}
    
    # Convex may return tokens nested under 'token' key
    if 'token' in tokens and isinstance(tokens['token'], dict):
        tokens = tokens['token']
        logger.info(f"Extracted 'token' subfield from Convex response")
    
    # Normalize Convex keys (camelCase) to expected snake_case
    normalized_tokens = {
        'access_token': tokens.get('access_token') or tokens.get('accessToken'),
        'refresh_token': tokens.get('refresh_token') or tokens.get('refreshToken'),
        'expiry_date': tokens.get('expiry_date') or tokens.get('expiryDate'),
        'scope': tokens.get('scope', ''),
        'token_type': tokens.get('token_type') or tokens.get('tokenType', 'Bearer'),
    }
    
    return normalized_tokens


def validate_gmail_tokens(tokens: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Validate that Gmail tokens contain required fields.
    
    Args:
        tokens: Normalized token dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not tokens:
        return False, "Token data is empty"
    
    if not tokens.get('access_token'):
        return False, "Missing access_token"
    
    if not tokens.get('refresh_token'):
        return False, "Missing refresh_token"
    
    return True, ""


async def get_validated_gmail_tokens(user_id: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Get and validate Gmail tokens for a user from Convex.
    
    Args:
        user_id: The user's ID
        
    Returns:
        Tuple of (normalized_tokens, error_message)
        Returns (None, error_message) if tokens are invalid or missing
    """
    if not user_id or user_id.strip() == "string":
        return None, "Invalid user_id provided. Must be a valid identifier, not 'string'."
    
    logger.info(f"Fetching Gmail tokens from Convex for user_id={user_id}")
    
    try:
        # Get tokens from Convex
        tokens_result = await get_gmail_token(user_id)
        
        if not tokens_result.get('success', True) or not tokens_result.get('data'):
            return None, "No Gmail credentials found in Convex. User may need to authorize Gmail access first."
        
        tokens = tokens_result['data']
        logger.info(f"Raw tokens fetched from Convex for user {user_id}")
        
        # Check if token is None (no Gmail connection)
        if tokens is None:
            return None, "Gmail account not connected. Please connect your Gmail account first."
        
        # Normalize tokens
        normalized_tokens = normalize_gmail_tokens(tokens)
        
        # Validate tokens
        is_valid, error_msg = validate_gmail_tokens(normalized_tokens)
        if not is_valid:
            logger.error(f"Token validation failed for user {user_id}: {error_msg}")
            return None, f"Gmail token data missing required fields from Convex. User may need to re-authorize Gmail access. {error_msg}"
        
        logger.info(f"Successfully validated tokens for user {user_id}")
        return normalized_tokens, None
        
    except Exception as e:
        logger.exception(f"Exception while fetching tokens for user_id={user_id}: {str(e)}")
        return None, str(e) 