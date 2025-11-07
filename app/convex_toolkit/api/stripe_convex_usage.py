import httpx
import logging
from app.config import CONVEX_HTTP_URL
from datetime import datetime
from app.utility.async_resource_manager import managed_http_client

logger = logging.getLogger("stripe_convex_usage")


async def check_usage_event_exists(request_id: str, client: httpx.AsyncClient = None) -> bool:
    """
    Check if a usage event with the given requestId already exists (idempotency check).
    
    🔥 BRUTAL IDEMPOTENCY: Prevents duplicate usage logs from retries or recursive calls.
    
    Args:
        request_id: The run_id to check for
        client: Optional HTTP client (will create one if not provided)
    
    Returns:
        bool: True if event exists, False otherwise
    """
    if not request_id:
        return False
    
    url = f"{CONVEX_HTTP_URL}/api/usageEvents/checkUsageEventExists"
    payload = {"requestId": request_id}
    
    try:
        if client is None:
            async with managed_http_client("stripe_convex_usage", timeout=5.0) as managed_client:
                response = await managed_client.post(url, json=payload)
                response.raise_for_status()
                result = response.json()
                return result.get("exists", False)
        else:
            response = await client.post(url, json=payload, timeout=5.0)
            response.raise_for_status()
            result = response.json()
            return result.get("exists", False)
    except Exception as e:
        # 🔥 BRUTAL: If check fails, assume doesn't exist (allow logging)
        logger.warning(f"[check_usage_event_exists] Failed: {e}. Assuming doesn't exist.")
        return False


async def log_usage_event(
    user_id: str, 
    timestamp: int, 
    model: str, 
    status: str, 
    qty: int, 
    client: httpx.AsyncClient = None, 
    request_id: str = None,
    # New optional parameters for better tracking
    endpoint: str = None,
    method: str = None,
    path: str = None,
    status_code: int = None,
    user_agent: str = None,
    ip_address: str = None,
) -> dict:
    """
    Log a usage event with detailed tracking information.
    
    🔥 BRUTAL FIX: Uses timeout (5s) and managed_http_client to prevent retry accumulation.
    No retries - fails fast if Convex is slow.
    
    Args:
        user_id: The ID of the user performing the action
        timestamp: Unix timestamp of the event
        model: The model/endpoint being used
        status: Status of the request (e.g., 'success', 'error')
        qty: Quantity of usage (e.g., number of tokens, requests)
        client: Optional HTTP client (will create one if not provided)
        request_id: Optional unique ID for idempotency (run_id)
        endpoint: The API endpoint being called (e.g., 'api.openai.com')
        method: HTTP method (e.g., 'GET', 'POST')
        path: The path part of the URL (e.g., '/v1/chat/completions')
        status_code: HTTP status code of the response
        user_agent: The User-Agent header from the request
        ip_address: The IP address of the client
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/log"
    payload = {
        "userId": user_id,
        "timestamp": timestamp or int(datetime.now().timestamp()),
        "model": model,
        "status": status,
        "qty": qty,
        # Include all additional tracking fields if provided
        **({"endpoint": endpoint} if endpoint else {}),
        **({"method": method} if method else {}),
        **({"path": path} if path else {}),
        **({"statusCode": status_code} if status_code is not None else {}),
        **({"userAgent": user_agent} if user_agent else {}),
        **({"ip": ip_address} if ip_address else {}),
        **({"requestId": request_id} if request_id else {}),
    }
    logger.debug(f"[log_usage_event] Sending payload to {url}: {payload}")
    
    # 🔥 BRUTAL FIX: Use managed_http_client with 5s timeout, NO retries
    # Fail fast if Convex is slow - don't accumulate retries
    close_client = False
    if client is None:
        async with managed_http_client("stripe_convex_usage", timeout=5.0) as managed_client:
            client = managed_client
            try:
                response = await client.post(url, json=payload)
                logger.debug(f"[log_usage_event] Response status: {response.status_code}, body: {response.text}")
                response.raise_for_status()
                result = response.json()
                if not result.get("success", True):
                    logger.error(f"Convex usage log failed: {result}")
                return result
            except Exception as e:
                # 🔥 BRUTAL: Log but don't retry - fail fast
                logger.warning(f"[log_usage_event] Failed (non-retry): {e}. Payload: {payload}")
                # Return failure dict instead of raising - non-blocking
                return {"success": False, "error": str(e)}
    else:
        # Client provided - use it but with timeout
        try:
            response = await client.post(url, json=payload, timeout=5.0)
            logger.debug(f"[log_usage_event] Response status: {response.status_code}, body: {response.text}")
            response.raise_for_status()
            result = response.json()
            if not result.get("success", True):
                logger.error(f"Convex usage log failed: {result}")
            return result
        except Exception as e:
            logger.warning(f"[log_usage_event] Failed (non-retry): {e}. Payload: {payload}")
            return {"success": False, "error": str(e)}

async def get_usage_summary(user_id: str, client: httpx.AsyncClient = None) -> dict:
    """Get usage summary from Convex. If client is None, uses managed_http_client context manager."""
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/summary"
    try:
        if client is None:
            async with managed_http_client("stripe_convex_usage", timeout=10.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                return response.json()
        else:
            response = await client.get(url)
            response.raise_for_status()
            return response.json()
    except Exception as e:
        logger.error(f"Error getting usage summary: {e}")
        raise

async def reset_usage_for_period(user_id: str, period_start: int, period_end: int, included_requests: int, client: httpx.AsyncClient) -> dict:
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/reset"
    payload = {
        "userId": user_id,
        "periodStart": period_start,
        "periodEnd": period_end,
        "includedRequests": included_requests,
    }
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error resetting usage for period: {e}")
        raise

async def update_user_usage(
    user_id: str, 
    qty: int, 
    client: httpx.AsyncClient,
    # New optional parameters for better tracking
    endpoint: str = None,
    method: str = None,
    path: str = None,
    status_code: int = None,
    user_agent: str = None,
    ip_address: str = None,
) -> dict:
    """
    Update user's usage field in Convex with detailed tracking information.
    
    Args:
        user_id: The ID of the user
        qty: Quantity of usage to add
        client: HTTP client for making the request
        endpoint: The API endpoint being called
        method: HTTP method used
        path: The path part of the URL
        status_code: HTTP status code of the response
        user_agent: The User-Agent header from the request
        ip_address: The IP address of the client
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/log"
    now = int(datetime.now().timestamp())
    payload = {
        "userId": user_id,
        "timestamp": now,
        "model": "api_request",  # More descriptive default
        "status": "success" if status_code and status_code < 400 else "error",
        "qty": qty,
        # Include all additional tracking fields if provided
        **({"endpoint": endpoint} if endpoint else {}),
        **({"method": method} if method else {}),
        **({"path": path} if path else {}),
        **({"statusCode": status_code} if status_code is not None else {}),
        **({"userAgent": user_agent} if user_agent else {}),
        **({"ip": ip_address} if ip_address else {}),
    }
    logger.debug(f"[update_user_usage] Sending payload to {url}: {payload}")
    try:
        response = await client.post(url, json=payload)
        logger.debug(f"[update_user_usage] Response status: {response.status_code}, body: {response.text}")
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error updating user usage: {e}. Payload: {payload}. Response: {getattr(e, 'response', None) and getattr(e.response, 'text', None)}")
        raise

async def get_last_reported_overage(user_id: str, meter_name: str, client: httpx.AsyncClient = None) -> int | None:
    """
    Get the last reported overage for a user and meter from Convex.
    Returns the last overage value (int) or None if not set.
    If client is None, uses managed_http_client context manager.
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}"
    try:
        if client is None:
            async with managed_http_client("stripe_convex_usage", timeout=10.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                user = response.json()
                overages = user.get("lastReportedOverages", {})
                return overages.get(meter_name)
        else:
            response = await client.get(url)
            response.raise_for_status()
            user = response.json()
            overages = user.get("lastReportedOverages", {})
            return overages.get(meter_name)
    except Exception as e:
        logger.error(f"Error getting last reported overage: {e}")
        return None

async def set_last_reported_overage(user_id: str, meter_name: str, overage: int, client: httpx.AsyncClient = None) -> bool:
    """
    Set the last reported overage for a user and meter in Convex.
    Returns True if successful, False otherwise.
    If client is None, uses managed_http_client context manager.
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}"
    try:
        if client is None:
            async with managed_http_client("stripe_convex_usage", timeout=10.0) as client:
                # Fetch current lastReportedOverages
                response = await client.get(url)
                response.raise_for_status()
                user = response.json()
                overages = user.get("lastReportedOverages", {})
                overages[meter_name] = overage
                patch = {"lastReportedOverages": overages}
                response = await client.patch(url, json=patch)
                response.raise_for_status()
                return True
        else:
            # Fetch current lastReportedOverages
            response = await client.get(url)
            response.raise_for_status()
            user = response.json()
            overages = user.get("lastReportedOverages", {})
            overages[meter_name] = overage
            patch = {"lastReportedOverages": overages}
            response = await client.patch(url, json=patch)
            response.raise_for_status()
            return True
    except Exception as e:
        logger.error(f"Error setting last reported overage: {e}")
        return False

# NOTE: Do NOT perform any quota or overage calculations here. Only fetch raw usage counts from Convex.
# All quota/overage logic must use price_config.py in the business logic layer.