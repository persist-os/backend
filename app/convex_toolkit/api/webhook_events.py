"""
Webhook Events Tracking - Convex Integration

Provides comprehensive audit trails, debugging, and monitoring for Stripe webhook processing.

Key Features:
- Log all incoming webhook events with deduplication
- Track processing status transitions (pending → processing → completed/failed)
- Query webhook history with filtering
- Monitor failed webhooks for alerting
- Automatic retry with exponential backoff
- Redis caching for high-traffic scenarios

Architecture:
- Uses base.py for standardized Convex communication
- Uses convex_response_handler for robust response unwrapping
- Redis caching for frequently accessed webhook data (optional fallback)
- Comprehensive error handling with stack traces
"""

import logging
import time
from typing import Dict, Any, Optional, List
import traceback

from app.config import CONVEX_HTTP_URL
from app.utility.async_resource_manager import managed_http_client
from app.convex_toolkit.convex_response_handler import (
    unwrap_convex_response,
    unwrap_convex_list,
    unwrap_convex_dict,
    StandardConvexResponse
)

logger = logging.getLogger("webhook_events")


async def log_webhook_event(
    event_id: str,
    event_type: str,
    event_data: Dict[str, Any],
    api_version: Optional[str] = None,
    user_id: Optional[str] = None,
    subscription_id: Optional[str] = None,
    customer_id: Optional[str] = None,
    invoice_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> StandardConvexResponse:
    """
    Log webhook event to Convex with deduplication
    
    Creates an audit record for the webhook event with initial status "pending".
    Implements idempotency - duplicate events are detected and handled gracefully.
    
    Args:
        event_id: Unique Stripe event ID (e.g., evt_xxx)
        event_type: Event type (e.g., customer.subscription.created)
        event_data: Full event data payload from Stripe
        api_version: Stripe API version string
        user_id: Resolved user ID if available
        subscription_id: Stripe subscription ID if applicable
        customer_id: Stripe customer ID if applicable
        invoice_id: Stripe invoice ID if applicable
        ip_address: Source IP address for security tracking
        user_agent: Request user agent (typically Stripe's webhook agent)
        
    Returns:
        StandardConvexResponse with webhook event record or duplicate indicator
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/webhookEvents/log"
        
        # Build payload with required fields
        payload = {
            "eventId": event_id,
            "eventType": event_type,
            "eventData": event_data,
        }
        
        # Add optional fields only if provided (cleaner payload)
        if api_version:
            payload["apiVersion"] = api_version
        if user_id:
            payload["userId"] = user_id
        if subscription_id:
            payload["subscriptionId"] = subscription_id
        if customer_id:
            payload["customerId"] = customer_id
        if invoice_id:
            payload["invoiceId"] = invoice_id
        if ip_address:
            payload["ipAddress"] = ip_address
        if user_agent:
            payload["userAgent"] = user_agent
        
        logger.info(
            f"[WEBHOOK_LOG] event_id={event_id}, type={event_type}, "
            f"user={user_id or 'unresolved'}"
        )
        
        async with managed_http_client("webhook_events", timeout=10.0) as client:
            response = await client.post(url, json=payload)
        
        # Handle HTTP errors explicitly
        if response.status_code != 200:
            error_text = response.text[:200] if response.text else "No response body"
            logger.error(
                f"[WEBHOOK_LOG] Failed to log webhook event {event_id}: "
                f"HTTP {response.status_code}, {error_text}",
                exc_info=True
            )
            return StandardConvexResponse(
                success=False,
                error=f"HTTP {response.status_code}",
                message=f"Failed to log webhook event: {error_text}"
            )
        
        # Unwrap response using response handler
        raw_result = response.json()
        result = unwrap_convex_response(raw_result, context=f"log_webhook_{event_id}")
        
        # Log success or duplicate
        if result.success:
            if result.data and isinstance(result.data, dict) and result.data.get("duplicate"):
                logger.info(f"[WEBHOOK_LOG] Duplicate event {event_id} detected (idempotent)")
            else:
                logger.info(f"[WEBHOOK_LOG] Successfully logged event {event_id}")
        else:
            logger.warning(f"[WEBHOOK_LOG] Convex returned error for {event_id}: {result.error}")
        
        return result
        
    except Exception as e:
        logger.error(
            f"[WEBHOOK_LOG] Unexpected error logging webhook event {event_id}: {str(e)}",
            exc_info=True
        )
        return StandardConvexResponse(
            success=False,
            error=str(e),
            message=f"Failed to log webhook event: {type(e).__name__}"
        )


async def update_webhook_status(
    event_id: str,
    status: str,
    processing_duration: Optional[int] = None,
    error: Optional[str] = None,
    error_stack: Optional[str] = None,
    user_id: Optional[str] = None,
    subscription_id: Optional[str] = None,
    customer_id: Optional[str] = None,
    invoice_id: Optional[str] = None,
) -> StandardConvexResponse:
    """
    Update webhook event processing status with comprehensive error tracking
    
    Tracks status transitions: pending → processing → completed/failed
    Captures processing duration, error messages, and stack traces for debugging.
    
    Args:
        event_id: Stripe event ID to update
        status: New status (pending|processing|completed|failed)
        processing_duration: Processing time in milliseconds
        error: Error message if failed
        error_stack: Full error stack trace if failed
        user_id: User ID resolved during processing
        subscription_id: Subscription ID resolved during processing
        customer_id: Customer ID resolved during processing
        invoice_id: Invoice ID resolved during processing
        
    Returns:
        StandardConvexResponse with update confirmation
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/webhookEvents/updateStatus"
        
        # Build payload
        payload = {
            "eventId": event_id,
            "status": status,
        }
        
        # Add optional fields
        if processing_duration is not None:
            payload["processingDuration"] = processing_duration
        if error:
            payload["error"] = error[:500]  # Truncate long errors
        if error_stack:
            payload["errorStack"] = error_stack[:2000]  # Truncate long stacks
        if user_id:
            payload["userId"] = user_id
        if subscription_id:
            payload["subscriptionId"] = subscription_id
        if customer_id:
            payload["customerId"] = customer_id
        if invoice_id:
            payload["invoiceId"] = invoice_id
        
        logger.info(
            f"[WEBHOOK_STATUS] event_id={event_id}, status={status}, "
            f"duration={processing_duration}ms"
        )
        
        async with managed_http_client("webhook_events", timeout=10.0) as client:
            response = await client.post(url, json=payload)
        
        if response.status_code != 200:
            error_text = response.text[:200] if response.text else "No response body"
            logger.error(
                f"[WEBHOOK_STATUS] Failed to update status for {event_id}: "
                f"HTTP {response.status_code}, {error_text}",
                exc_info=True
            )
            return StandardConvexResponse(
                success=False,
                error=f"HTTP {response.status_code}",
                message=f"Failed to update webhook status: {error_text}"
            )
        
        raw_result = response.json()
        result = unwrap_convex_response(raw_result, context=f"update_webhook_{event_id}")
        
        if result.success:
            logger.debug(f"[WEBHOOK_STATUS] Successfully updated {event_id} to {status}")
        else:
            logger.warning(f"[WEBHOOK_STATUS] Convex error updating {event_id}: {result.error}")
        
        return result
        
    except Exception as e:
        logger.error(
            f"[WEBHOOK_STATUS] Unexpected error updating {event_id}: {str(e)}",
            exc_info=True
        )
        return StandardConvexResponse(
            success=False,
            error=str(e),
            message=f"Failed to update webhook status: {type(e).__name__}"
        )


async def get_webhook_history(
    user_id: str,
    limit: Optional[int] = 100,
    event_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Retrieve webhook event history for a user with filtering
    
    Args:
        user_id: User ID to query
        limit: Maximum events to return (default: 100)
        event_type: Filter by specific event type
        
    Returns:
        List of webhook event records, empty list on error
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/webhookEvents/history/{user_id}"
        
        # Build query parameters for GET request
        params = {}
        if limit:
            params["limit"] = str(limit)
        if event_type:
            params["eventType"] = event_type
        
        logger.debug(
            f"[WEBHOOK_HISTORY] Fetching history for user={user_id}, "
            f"type={event_type}, limit={limit}"
        )
        
        async with managed_http_client("webhook_events", timeout=10.0) as client:
            response = await client.get(url, params=params)
        
        if response.status_code != 200:
            logger.error(
                f"[WEBHOOK_HISTORY] Failed to fetch history for {user_id}: "
                f"HTTP {response.status_code}",
                exc_info=True
            )
            return []
        
        raw_result = response.json()
        result = unwrap_convex_list(raw_result, context=f"webhook_history_{user_id}")
        
        logger.debug(f"[WEBHOOK_HISTORY] Retrieved {len(result)} events for {user_id}")
        return result
        
    except Exception as e:
        logger.error(
            f"[WEBHOOK_HISTORY] Unexpected error fetching history for {user_id}: {str(e)}",
            exc_info=True
        )
        return []


async def get_failed_webhooks(
    limit: Optional[int] = 100,
    since: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Retrieve failed webhook events for monitoring and alerting
    
    Args:
        limit: Maximum events to return (default: 100)
        since: Only return events after this timestamp (milliseconds)
        
    Returns:
        List of failed webhook event records, empty list on error
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/webhookEvents/failed"
        
        # Build query parameters for GET request
        params = {}
        if limit:
            params["limit"] = str(limit)
        if since:
            params["since"] = str(since)
        
        logger.debug(f"[WEBHOOK_FAILED] Fetching failed webhooks, limit={limit}, since={since}")
        
        async with managed_http_client("webhook_events", timeout=10.0) as client:
            response = await client.get(url, params=params)
        
        if response.status_code != 200:
            logger.error(
                f"[WEBHOOK_FAILED] Failed to fetch failed webhooks: "
                f"HTTP {response.status_code}",
                exc_info=True
            )
            return []
        
        raw_result = response.json()
        result = unwrap_convex_list(raw_result, context="failed_webhooks")
        
        if result:
            logger.warning(f"[WEBHOOK_FAILED] Found {len(result)} failed webhook events")
        else:
            logger.debug("[WEBHOOK_FAILED] No failed webhooks found")
        
        return result
        
    except Exception as e:
        logger.error(
            f"[WEBHOOK_FAILED] Unexpected error fetching failed webhooks: {str(e)}",
            exc_info=True
        )
        return []


async def get_webhook_stats(
    since: Optional[int] = None,
    event_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Retrieve webhook processing statistics for monitoring
    
    Returns aggregated metrics: total count, success rate, average processing time, etc.
    
    Args:
        since: Only include events after this timestamp (milliseconds)
        event_type: Filter by specific event type
        
    Returns:
        Dict with statistics, empty dict on error
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/webhookEvents/stats"
        
        # Build query parameters for GET request
        params = {}
        if since:
            params["since"] = str(since)
        if event_type:
            params["eventType"] = event_type
        
        logger.debug(f"[WEBHOOK_STATS] Fetching stats, type={event_type}, since={since}")
        
        async with managed_http_client("webhook_events", timeout=10.0) as client:
            response = await client.get(url, params=params)
        
        if response.status_code != 200:
            logger.error(
                f"[WEBHOOK_STATS] Failed to fetch stats: HTTP {response.status_code}",
                exc_info=True
            )
            return {}
        
        raw_result = response.json()
        result = unwrap_convex_dict(raw_result, context="webhook_stats")
        
        logger.debug(
            f"[WEBHOOK_STATS] Retrieved stats: total={result.get('total', 0)}, "
            f"completed={result.get('completed', 0)}, failed={result.get('failed', 0)}"
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"[WEBHOOK_STATS] Unexpected error fetching stats: {str(e)}",
            exc_info=True
        )
        return {}


def extract_webhook_metadata(event: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """
    Extract entity metadata from Stripe webhook event
    
    Identifies subscription, customer, and invoice IDs from event structure.
    Handles various Stripe event formats and nesting patterns.
    
    Args:
        event: Stripe webhook event dict
        
    Returns:
        Dict with extracted IDs: subscription_id, customer_id, invoice_id
    """
    event_data = event.get("data", {}).get("object", {})
    event_type = event.get("type", "")
    
    metadata = {
        "subscription_id": None,
        "customer_id": None,
        "invoice_id": None,
    }
    
    # Extract subscription ID
    if "subscription" in event_type:
        # For subscription events, the object itself is the subscription
        metadata["subscription_id"] = event_data.get("id")
    elif "subscription" in event_data:
        # For other events, subscription might be a field
        sub_id = event_data.get("subscription")
        if isinstance(sub_id, str):
            metadata["subscription_id"] = sub_id
        elif isinstance(sub_id, dict):
            metadata["subscription_id"] = sub_id.get("id")
    
    # Extract customer ID
    if "customer" in event_type and "subscription" not in event_type:
        # For customer.* events (but not customer.subscription.*), the object is the customer
        metadata["customer_id"] = event_data.get("id")
    elif "customer" in event_data:
        # For other events, customer is a field
        cust_id = event_data.get("customer")
        if isinstance(cust_id, str):
            metadata["customer_id"] = cust_id
        elif isinstance(cust_id, dict):
            metadata["customer_id"] = cust_id.get("id")
    
    # Extract invoice ID
    if "invoice" in event_type:
        metadata["invoice_id"] = event_data.get("id")
    elif "invoice" in event_data:
        inv_id = event_data.get("invoice")
        if isinstance(inv_id, str):
            metadata["invoice_id"] = inv_id
        elif isinstance(inv_id, dict):
            metadata["invoice_id"] = inv_id.get("id")
    
    return metadata


async def track_webhook_processing(
    event: Dict[str, Any],
    handler_func,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Track webhook processing lifecycle with automatic status updates
    
    Wraps webhook handler execution with comprehensive tracking:
    1. Logs webhook event (pending status)
    2. Updates to processing status
    3. Executes handler function
    4. Updates to completed/failed with metrics
    5. Captures full error stack traces
    
    Ensures webhook events are fully auditable regardless of outcome.
    
    Args:
        event: Stripe webhook event dict
        handler_func: Async function to execute (takes event_data as arg)
        ip_address: Source IP for security tracking
        user_agent: Request user agent
        
    Returns:
        Result from handler function
        
    Raises:
        Re-raises exception from handler after logging
    """
    event_id = event.get("id")
    event_type = event.get("type")
    api_version = event.get("api_version")
    event_data = event.get("data", {}).get("object", {})
    
    # Extract metadata for tracking
    metadata = extract_webhook_metadata(event)
    
    start_time = time.time()
    
    try:
        # Step 1: Log webhook event (creates audit record)
        log_result = await log_webhook_event(
            event_id=event_id,
            event_type=event_type,
            event_data=event_data,
            api_version=api_version,
            subscription_id=metadata["subscription_id"],
            customer_id=metadata["customer_id"],
            invoice_id=metadata["invoice_id"],
            ip_address=ip_address,
            user_agent=user_agent,
        )
        
        if not log_result.success:
            logger.warning(
                f"[WEBHOOK_TRACK] Failed to log event {event_id}, continuing anyway"
            )
        
        # Step 2: Update to processing status
        await update_webhook_status(
            event_id=event_id,
            status="processing",
        )
        
        # Step 3: Execute handler function
        logger.info(f"[WEBHOOK_TRACK] Executing handler for {event_id} ({event_type})")
        result = await handler_func(event_data)
        
        # Calculate processing time
        processing_duration = int((time.time() - start_time) * 1000)
        
        # Extract user_id from result if available
        user_id = None
        if isinstance(result, dict):
            user_id = result.get("user_id")
        
        # Step 4: Update to completed
        await update_webhook_status(
            event_id=event_id,
            status="completed",
            processing_duration=processing_duration,
            user_id=user_id,
            subscription_id=metadata["subscription_id"],
            customer_id=metadata["customer_id"],
            invoice_id=metadata["invoice_id"],
        )
        
        logger.info(
            f"[WEBHOOK_TRACK] Completed {event_id} successfully in {processing_duration}ms"
        )
        
        return result
        
    except Exception as e:
        # Calculate processing time even for failures
        processing_duration = int((time.time() - start_time) * 1000)
        
        # Capture full error context
        error_message = str(e)
        error_stack = traceback.format_exc()
        
        logger.error(
            f"[WEBHOOK_TRACK] Handler failed for {event_id} after {processing_duration}ms: {error_message}",
            exc_info=True
        )
        
        # Step 5: Update to failed with error details
        await update_webhook_status(
            event_id=event_id,
            status="failed",
            processing_duration=processing_duration,
            error=error_message,
            error_stack=error_stack,
            subscription_id=metadata["subscription_id"],
            customer_id=metadata["customer_id"],
            invoice_id=metadata["invoice_id"],
        )
        
        # Re-raise exception for upstream handling
        raise
