"""
User Management API Routes

Handles user account operations including deletion with proper Stripe cleanup.
"""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
import logging

from app.auth.api_keys.jwt_utils import validate_firebase_jwt
from app.subscription.subscription_service import cancel_subscription
from app.convex_toolkit.api.stripe_convex import get_user_id_from_customer
from app.subscription.utility.stripe_client import get_customer_id_from_db
from app.utility.log_sanitizer import sanitize_user_id_for_log
import stripe

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/user", tags=["User"])


class DeleteAccountRequest(BaseModel):
    """Request to delete user account"""
    userId: str = Field(..., description="Firebase user ID")


class DeleteAccountResponse(BaseModel):
    """Response from account deletion"""
    success: bool
    message: str
    details: Optional[Dict[str, Any]] = None
    errors: Optional[Dict[str, Any]] = None


@router.post("/delete-account", response_model=DeleteAccountResponse)
async def delete_account(request: DeleteAccountRequest, http_request: Request):
    """
    Delete user account and all associated data.
    
    This endpoint:
    1. Validates authentication
    2. Cancels active Stripe subscription (if any)
    3. Deletes Stripe customer (if any)
    4. Returns success so frontend can proceed with Convex data deletion
    
    The Convex data deletion happens in the frontend mutation after this succeeds.
    
    Args:
        request: DeleteAccountRequest with userId
        http_request: FastAPI request object
        
    Returns:
        DeleteAccountResponse with deletion status and details
    """
    try:
        user_id = request.userId
        user_hash = sanitize_user_id_for_log(user_id)
        logger.info(f"[DELETE_ACCOUNT] Starting account deletion for user {user_hash}")
        
        # Authenticate the request
        auth_header = http_request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid Authorization header"
            )
        
        token = auth_header.split(" ", 1)[1]
        is_valid, jwt_user_id = await validate_firebase_jwt(token)
        
        if not is_valid or jwt_user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed or user ID mismatch"
            )
        
        deletion_details = {
            "stripe_subscription_cancelled": False,
            "stripe_customer_deleted": False,
            "subscription_id": None,
            "customer_id": None
        }
        errors = {}
        
        # Cancel Stripe subscription if exists
        try:
            logger.info(f"[DELETE_ACCOUNT] Attempting to cancel subscription for user {user_hash}")
            subscription_result = await cancel_subscription(
                user_id=user_id,
                cancel_at_period_end=False,  # Cancel immediately
                cancellation_reason="account_deletion"
            )
            deletion_details["stripe_subscription_cancelled"] = True
            deletion_details["subscription_id"] = subscription_result.get("subscription_id")
            logger.info(f"[DELETE_ACCOUNT] Subscription cancelled for user {user_hash}")
        except HTTPException as e:
            if e.status_code == 404:
                logger.info(f"[DELETE_ACCOUNT] No active subscription found for user {user_hash}")
                deletion_details["stripe_subscription_cancelled"] = None  # No subscription to cancel
            else:
                logger.error(f"[DELETE_ACCOUNT] Failed to cancel subscription: {e.detail}")
                errors["subscription_cancellation"] = str(e.detail)
        except Exception as e:
            logger.error(f"[DELETE_ACCOUNT] Error cancelling subscription: {str(e)}", exc_info=True)
            errors["subscription_cancellation"] = str(e)
        
        # Delete Stripe customer if exists
        try:
            logger.info(f"[DELETE_ACCOUNT] Attempting to delete Stripe customer for user {user_hash}")
            customer_id = await get_customer_id_from_db(user_id)
            
            if customer_id:
                # Delete the customer in Stripe
                stripe.Customer.delete(customer_id)
                deletion_details["stripe_customer_deleted"] = True
                deletion_details["customer_id"] = customer_id
                logger.info(f"[DELETE_ACCOUNT] Stripe customer {customer_id} deleted for user {user_hash}")
            else:
                logger.info(f"[DELETE_ACCOUNT] No Stripe customer found for user {user_hash}")
                deletion_details["stripe_customer_deleted"] = None  # No customer to delete
        except Exception as e:
            logger.error(f"[DELETE_ACCOUNT] Error deleting Stripe customer: {str(e)}", exc_info=True)
            errors["customer_deletion"] = str(e)
        
        # Determine overall success
        # Account deletion succeeds even if Stripe cleanup has errors
        # This prevents users from being stuck if Stripe data is already gone
        success = True
        
        if errors:
            logger.warning(f"[DELETE_ACCOUNT] Account deletion completed with errors for user {user_hash}: {errors}")
            message = "Account deletion initiated with some Stripe cleanup errors"
        else:
            logger.info(f"[DELETE_ACCOUNT] Account deletion completed successfully for user {user_hash}")
            message = "Account deletion completed successfully"
        
        return DeleteAccountResponse(
            success=success,
            message=message,
            details=deletion_details,
            errors=errors if errors else None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[DELETE_ACCOUNT] Unexpected error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete account: {str(e)}"
        )

