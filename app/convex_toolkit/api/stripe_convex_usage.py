import httpx
import logging
from app.config import CONVEX_HTTP_URL
from datetime import datetime

logger = logging.getLogger("stripe_convex_usage")

# Utility to get a shared async client (pattern from stripe_convex.py)
_async_client: httpx.AsyncClient | None = None

def get_async_client() -> httpx.AsyncClient:
    global _async_client
    if _async_client is None or _async_client.is_closed:
        _async_client = httpx.AsyncClient(timeout=30.0)
    return _async_client

async def log_usage_event(user_id: str, timestamp: int, model: str, status: str, qty: int, request_id: str = None) -> dict:
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/log"
    payload = {
        "userId": user_id,
        "timestamp": timestamp or int(datetime.now().timestamp()),
        "model": model,
        "status": status,
        "qty": qty,
    }
    if request_id:
        payload["request_id"] = request_id
    logger.debug(f"[log_usage_event] Sending payload to {url}: {payload}")
    client = get_async_client()
    try:
        response = await client.post(url, json=payload)
        logger.debug(f"[log_usage_event] Response status: {response.status_code}, body: {response.text}")
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error logging usage event: {e}. Payload: {payload}. Response: {getattr(e, 'response', None) and getattr(e.response, 'text', None)}")
        raise

async def get_usage_summary(user_id: str) -> dict:
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/summary"
    client = get_async_client()
    try:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error getting usage summary: {e}")
        raise

async def reset_usage_for_period(user_id: str, period_start: int, period_end: int, included_requests: int) -> dict:
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/reset"
    payload = {
        "userId": user_id,
        "periodStart": period_start,
        "periodEnd": period_end,
        "includedRequests": included_requests,
    }
    client = get_async_client()
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error resetting usage for period: {e}")
        raise

async def update_user_usage(user_id: str, qty: int) -> dict:
    """
    Update user's usage field in Convex. This must include userId and qty, and for compatibility with the /usage/log endpoint, also provide a valid timestamp, model, and status.
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/usage/log"
    now = int(datetime.now().timestamp())
    payload = {
        "userId": user_id,
        "timestamp": now,
        "model": "update",
        "status": "update",
        "qty": qty,
    }
    logger.debug(f"[update_user_usage] Sending payload to {url}: {payload}")
    client = get_async_client()
    try:
        response = await client.post(url, json=payload)
        logger.debug(f"[update_user_usage] Response status: {response.status_code}, body: {response.text}")
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error updating user usage: {e}. Payload: {payload}. Response: {getattr(e, 'response', None) and getattr(e.response, 'text', None)}")
        raise

async def get_last_reported_overage(user_id: str, meter_name: str) -> int | None:
    """
    Get the last reported overage for a user and meter from Convex.
    Returns the last overage value (int) or None if not set.
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}"
    client = get_async_client()
    try:
        response = await client.get(url)
        response.raise_for_status()
        user = response.json()
        overages = user.get("lastReportedOverages", {})
        return overages.get(meter_name)
    except Exception as e:
        logger.error(f"Error getting last reported overage: {e}")
        return None

async def set_last_reported_overage(user_id: str, meter_name: str, overage: int) -> bool:
    """
    Set the last reported overage for a user and meter in Convex.
    Returns True if successful, False otherwise.
    """
    url = f"{CONVEX_HTTP_URL}/api/users/{user_id}"
    client = get_async_client()
    try:
        # PATCH the user's lastReportedOverages field
        patch = {"lastReportedOverages": {meter_name: overage}}
        response = await client.patch(url, json=patch)
        response.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"Error setting last reported overage: {e}")
        return False
