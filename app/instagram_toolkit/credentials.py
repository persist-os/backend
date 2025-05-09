from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

def rebuild_instagram_credentials(creds_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Takes raw credentials from a request and rebuilds
    the appropriate credential structure needed for Instagram API in the 
    Cloud Task.
    
    Args:
        creds_dict: Dictionary containing access_token and other auth data
        
    Returns:
        Dictionary with properly formatted Instagram credentials
    """
    if not creds_dict:
        raise ValueError("No credentials provided")
    
    if "access_token" not in creds_dict:
        raise ValueError("Missing required 'access_token' in credentials")
    
    # Build credentials dict with required fields
    instagram_creds = {
        "access_token": creds_dict["access_token"],
        "user_id": creds_dict.get("user_id"),
        "expires_at": creds_dict.get("expires_at")
    }
    
    logger.info(f"Successfully rebuilt Instagram credentials for user ID: {instagram_creds.get('user_id')}")
    return instagram_creds 