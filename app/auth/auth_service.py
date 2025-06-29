from fastapi import Request, HTTPException, status
from typing import Dict, List, Optional, Any, Tuple

# Import API key management functions
from app.auth.api_keys.management import generate_api_key, get_user_keys, revoke_api_key
from app.auth.api_keys.validation_utility import (
    validate_api_key_with_cache,
    validate_api_key_direct,
    get_api_key_from_bearer_header
)


class AuthService:
    """
    Comprehensive authentication service that handles both API key management
    and request authentication with direct function calls (no FastAPI dependencies).
    """
    
    @staticmethod
    async def authenticate_request(request: Request) -> str:
        """
        Authenticates a request and returns the user ID.
        
        Args:
            request: The FastAPI request object
            
        Returns:
            str: The authenticated user ID
            
        Raises:
            HTTPException: If authentication fails
        """
        # Try to get API key from request
        api_key = await get_api_key_from_bearer_header(request)
        
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing API key or token"
            )
            
        # Validate the API key
        is_valid, key_data = await validate_api_key_with_cache(api_key)
        
        if not is_valid or not key_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key or token"
            )
            
        user_id = key_data.get("user_id")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user identification"
            )
            
        return user_id
    
    @staticmethod
    async def authenticate_api_key(api_key: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """
        Validate an API key directly.
        
        Args:
            api_key: The API key to validate
            
        Returns:
            Tuple containing:
                - is_valid: Whether the key is valid
                - key_data: Key data if valid, None otherwise
        """
        return await validate_api_key_with_cache(api_key)
    
    @staticmethod
    async def generate_key(user_id: str, scopes: Optional[List[str]] = None, 
                         rate_tier: str = "standard", client_type: str = "web") -> Dict[str, Any]:
        """
        Generate a new API key for a user.
        
        Args:
            user_id: The user ID to associate with the key
            scopes: Optional list of permission scopes
            rate_tier: Rate limiting tier for the key
            
        Returns:
            Dictionary with API key data
        """
        return await generate_api_key(user_id, scopes, rate_tier, client_type)
    
    @staticmethod
    async def get_keys(user_id: str) -> Dict[str, Any]:
        """
        Get all API keys for a user.
        
        Args:
            user_id: The user ID to get keys for
            
        Returns:
            Dictionary with API keys data
        """
        return await get_user_keys(user_id)
    
    @staticmethod
    async def revoke_key(user_id: str, key_id: str) -> Dict[str, Any]:
        """
        Revoke an API key.
        
        Args:
            user_id: The user ID that owns the key
            key_id: The ID of the key to revoke
            
        Returns:
            Dictionary with operation result
        """
        return await revoke_api_key(user_id, key_id)


# Create a singleton instance for easier imports
auth_service = AuthService()
