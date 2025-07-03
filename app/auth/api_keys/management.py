from typing import Optional, Dict, Any, List
import json
import logging
import uuid
from app.auth.api_keys.generate import generate_raw_api_key, hash_api_key
from app.convex_toolkit.api.api_keys import insert_api_key, get_user_api_keys, delete_api_key

logger = logging.getLogger(__name__)

async def generate_api_key(user_id: str, scopes: Optional[List[str]] = None, rate_tier: str = "standard", client_type: str = "web") -> Dict[str, Any]:
    """
    Generates a new API key for the specified user and stores it in Convex.
    
    Args:
        user_id: The user ID to associate with the key
        scopes: Optional list of permission scopes
        rate_tier: Rate limiting tier for the key
        
    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - key: The raw API key (only returned at creation time)
            - key_id: Unique identifier for the key
            - user_id: The user ID the key belongs to
            - scopes: Permission scopes for the key
            - rate_tier: Rate limiting tier
            - error: Error message if operation failed
    """
    if not user_id:
        logger.error("User ID is required when generating an API key")
        return {
            "success": False,
            "error": "User ID is required"
        }
        
    try:
        # Generate a new API key
        raw_key = generate_raw_api_key(user_id)
        
        # Hash for storage
        key_hash = hash_api_key(raw_key)
        
        # Generate a unique ID for this key
        key_id = str(uuid.uuid4())
        
        # Normalize scopes
        if not scopes:
            scopes = ["all"]
        elif not isinstance(scopes, list):
            logger.error(f"Invalid scopes format for user {user_id}: {scopes}")
            return {
                "success": False,
                "error": "Scopes must be a list of strings"
            }
            
        # Validate rate tier
        valid_rate_tiers = ["standard", "premium", "unlimited"]
        if rate_tier not in valid_rate_tiers:
            logger.warning(f"Invalid rate tier '{rate_tier}' for user {user_id}, using 'standard'")
            rate_tier = "standard"
            
        # 🔒 SINGLE SESSION ENFORCEMENT: Delete all existing API keys for this user
        # This prevents account sharing by ensuring only one active session per user
        try:
            logger.info(f"🔒 Enforcing single session - deleting all existing API keys for user {user_id}")
            existing_keys = await get_user_api_keys(user_id=user_id)
            if existing_keys and len(existing_keys) > 0:
                for existing_key in existing_keys:
                    if 'key_id' in existing_key:
                        deletion_success = await delete_api_key(key_id=existing_key['key_id'], user_id=user_id)
                        if deletion_success:
                            logger.info(f"✅ Deleted existing API key {existing_key['key_id']} for user {user_id}")
                        else:
                            logger.warning(f"⚠️ Failed to delete existing API key {existing_key['key_id']} for user {user_id}")
                logger.info(f"🔒 Single session enforcement complete - deleted {len(existing_keys)} existing keys for user {user_id}")
            else:
                logger.info(f"🔒 No existing API keys found for user {user_id} - proceeding with new key creation")
        except Exception as delete_error:
            # Don't fail the entire operation if deletion fails - log and continue
            logger.error(f"⚠️ Error during single session enforcement for user {user_id}: {delete_error}")
            logger.info(f"Continuing with new API key creation despite deletion error")
            
        # Store in Convex
        await insert_api_key(
            user_id=user_id, 
            key_hash=key_hash, 
            key_id=key_id, 
            scopes=scopes, 
            rate_tier=rate_tier,
            client_type=client_type
        )
        
        # Return the data (this is the only time the raw key will be available)
        return {
            "success": True,
            "key": raw_key,
            "key_id": key_id,
            "user_id": user_id,
            "scopes": scopes,
            "rate_tier": rate_tier
        }
    except Exception as e:
        logger.error(f"Error generating API key for user {user_id}: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to generate API key: {str(e)}"
        }

async def get_user_keys(user_id: str) -> Dict[str, Any]:
    """
    Retrieves all API keys for a user from Convex.
    
    Args:
        user_id: The user ID to get keys for
        
    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - keys: List of key information (without raw keys)
            - error: Error message if operation failed
    """
    if not user_id:
        logger.error("User ID is required when retrieving API keys")
        return {
            "success": False,
            "error": "User ID is required"
        }
        
    try:
        # Query Convex for the user's keys
        keys = await get_user_api_keys(user_id=user_id)
        
        if keys is None:
            logger.warning(f"Error or no response retrieving API keys for user {user_id}")
            return {
                "success": False,
                "error": "Failed to retrieve API keys from the database"
            }
            
        # Return empty list if no keys found
        if len(keys) == 0:
            logger.info(f"No API keys found for user {user_id}")
            
        return {
            "success": True,
            "keys": keys
        }
    except Exception as e:
        logger.error(f"Error retrieving API keys for user {user_id}: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to retrieve API keys: {str(e)}"
        }

async def revoke_api_key(user_id: Optional[str] = None, key_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Revokes an API key by deleting it from Convex.
    
    Args:
        user_id: Optional user ID to verify ownership
        key_id: The ID of the key to revoke
        
    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - message: Success message if operation succeeded
            - error: Error message if operation failed
    """
    try:
        if not key_id:
            logger.error("Key ID is required when revoking an API key")
            return {
                "success": False,
                "error": "key_id is required"
            }
            
        # Call Convex to delete the key
        success = await delete_api_key(key_id=key_id, user_id=user_id)
        
        if success:
            logger.info(f"Successfully revoked API key {key_id} for user {user_id or 'unknown'}")
            return {
                "success": True,
                "message": f"API key {key_id} revoked successfully"
            }
        else:
            logger.warning(f"Failed to revoke API key {key_id} for user {user_id or 'unknown'}")
            return {
                "success": False,
                "error": "Failed to revoke API key"
            }
    except Exception as e:
        logger.error(f"Error revoking API key {key_id} for user {user_id or 'unknown'}: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to revoke API key: {str(e)}"
        } 