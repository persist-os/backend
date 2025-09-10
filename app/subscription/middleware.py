"""
Subscription enforcement middleware for blocking users without active subscriptions.
This middleware runs after authentication and before route handlers to ensure
only users with valid subscriptions can access the platform.
"""

import logging
from typing import Optional, Dict, Any
from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.convex_toolkit.api.stripe_convex import get_subscription_from_db
from app.subscription.utility.stripe_client import get_subscription_status

logger = logging.getLogger("subscription_middleware")

class SubscriptionEnforcementMiddleware(BaseHTTPMiddleware):
    """
    Middleware that enforces subscription requirements for all API requests.
    Users without active subscriptions are blocked from accessing the platform.
    """

    def __init__(self, app, exempt_paths: Optional[list] = None):
        super().__init__(app)
        # Paths that don't require subscription (auth, subscription management, etc.)
        self.exempt_paths = exempt_paths or [
            "/api/v1/subscription/",  # Subscription management endpoints
            "/api/v1/api-keys/",      # API key management
            "/auth/",                 # Authentication endpoints
            "/health",                # Health check
            "/docs",                  # API documentation
            "/redoc",                 # API documentation
            "/openapi.json",          # OpenAPI schema
            "/static/",               # Static files
            "/",                      # Root endpoint
        ]

    def _is_exempt_path(self, path: str) -> bool:
        """Check if the path is exempt from subscription requirements."""
        return any(path.startswith(exempt_path) for exempt_path in self.exempt_paths)

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        method = request.method

        logger.info(f"Subscription middleware processing: {method} {path}")

        # Skip subscription check for exempt paths
        if self._is_exempt_path(path):
            logger.debug(f"Subscription check skipped for exempt path: {method} {path}")
            return await call_next(request)

        # Skip subscription check for OPTIONS requests (CORS preflight)
        if method == "OPTIONS":
            return await call_next(request)

        # Get user_id from request state (set by auth middleware)
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            logger.warning(f"No user_id found in request state for {method} {path}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "error": "Authentication required",
                    "detail": "User must be authenticated to access this resource"
                }
            )
        
        logger.info(f"Subscription check for user {user_id} on {method} {path}")

        # Check if user has an active subscription
        try:
            subscription_status = await get_subscription_status(user_id)
            is_subscribed = subscription_status.get("is_subscribed", False)
            plan_type = subscription_status.get("plan_type", "none")
            status = subscription_status.get("status", "inactive")
            
            logger.info(f"Subscription check for user {user_id}: is_subscribed={is_subscribed}, plan_type={plan_type}, status={status}")

            # Block access if user doesn't have an active subscription
            # A user must have:
            # 1. is_subscribed=true AND a valid plan_type (not "none")
            # 2. AND status must be "active" or "trialing" or "free"
            has_valid_subscription = (
                is_subscribed and 
                plan_type != "none" and 
                status in ["active", "trialing", "free"]
            )
            
            if not has_valid_subscription:
                logger.warning(f"Blocking access for user {user_id}: No valid subscription (is_subscribed={is_subscribed}, plan_type={plan_type}, status={status})")
                return JSONResponse(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    content={
                        "error": "Subscription required",
                        "detail": "You need an active subscription to access this platform. Please subscribe to continue.",
                        "code": "SUBSCRIPTION_REQUIRED",
                        "upgrade_path": "/dashboard/subscribe-tab/subscription",
                        "subscription_status": {
                            "is_subscribed": is_subscribed,
                            "plan_type": plan_type,
                            "status": status
                        }
                    },
                    headers={
                        "X-Subscription-Required": "true",
                        "X-Upgrade-Path": "/dashboard/subscribe-tab/subscription"
                    }
                )

            # User has valid subscription, allow request to proceed
            logger.debug(f"Subscription check passed for user {user_id} with plan {plan_type}")
            return await call_next(request)

        except Exception as e:
            logger.error(f"Error checking subscription for user {user_id}: {str(e)}")
            # On error, block access to be safe
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "error": "Subscription verification failed",
                    "detail": "Unable to verify subscription status. Please try again later.",
                    "code": "SUBSCRIPTION_CHECK_FAILED"
                }
            )
