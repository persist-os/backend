"""
Authentication utilities for API routes.

This module provides reusable authentication and authorization helpers
following the established patterns in the codebase.
"""

from fastapi import Request
from app.models.persona_crystallization_errors import (
    AuthenticationError, AuthorizationError
)
from app.auth.auth_service import auth_service


async def authenticate_user_from_request(request: Request, request_id: str, operation: str) -> str:
    """
    Authenticate user from request and return user ID.
    
    Args:
        request: FastAPI request object
        request_id: Request ID for logging
        operation: Operation name for logging
        
    Returns:
        str: Authenticated user ID
        
    Raises:
        AuthenticationError: If authentication fails
    """
    try:
        # Get the authenticated user ID from request state or authenticate
        if hasattr(request.state, "user_id") and request.state.user_id:
            authenticated_user_id = request.state.user_id
        else:
            authenticated_user_id = await auth_service.authenticate_request(request)
        
        print(f"[{operation}] Request {request_id}: Authentication successful for user {authenticated_user_id}")
        return authenticated_user_id
        
    except Exception as e:
        print(f"[{operation}] Request {request_id}: Authentication failed: {str(e)}")
        raise AuthenticationError(
            detail="Authentication failed",
            request_id=request_id
        )


async def authenticate_and_authorize_user_access(
    request: Request, 
    target_user_id: str, 
    request_id: str, 
    operation: str
) -> str:
    """
    Authenticate user and verify they can access the target user's data.
    
    Args:
        request: FastAPI request object
        target_user_id: User ID that the request is trying to access
        request_id: Request ID for logging  
        operation: Operation name for logging
        
    Returns:
        str: Authenticated user ID
        
    Raises:
        AuthenticationError: If authentication fails
        AuthorizationError: If user cannot access target user's data
    """
    # First authenticate the user
    authenticated_user_id = await authenticate_user_from_request(request, request_id, operation)
    
    # Security check: Ensure authenticated user can only access their own data
    if authenticated_user_id != target_user_id:
        print(f"[{operation}] Request {request_id}: Authorization failed - user {authenticated_user_id} tried to access data for {target_user_id}")
        raise AuthorizationError(
            detail="You can only access your own data",
            resource_type="user_data",
            resource_id=target_user_id,
            request_id=request_id
        )
    
    return authenticated_user_id
