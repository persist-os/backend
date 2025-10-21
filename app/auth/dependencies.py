"""
Authentication dependencies for FastAPI routes.

Contains reusable auth dependencies to prevent circular imports.
"""

import logging
from fastapi import Request

logger = logging.getLogger(__name__)


async def get_api_key_or_token(request: Request):
    """Simple dependency that leverages the authentication from rate limiter middleware."""
    # Check if user is already authenticated by the rate limiter middleware
    if hasattr(request.state, "user_id") and request.state.user_id:
        return {"user_id": request.state.user_id, "from_middleware": True}
    
    # For public paths (already verified by middleware)
    from app.rate_limiter.middleware import _is_public_path
    if _is_public_path(request.url.path, request.method):
        return {"public": True}

    # This should not happen as rate limiter middleware should have authenticated or rejected the request already
    logger.warning(f"⚠️ Request reached route handler without authentication: {request.url.path}")
    return {}

