"""
Convex-based rate limiting strategy for use as a fallback when Redis is unavailable
"""
import time
import logging
import json
import asyncio
from typing import Dict, Tuple, List, Optional, Any
from datetime import datetime, timedelta

from app.config import CONVEX_HTTP_URL
from app.convex_toolkit.api.rate_limit import get_rate_limit_data, add_rate_limit_request
from .core import RateLimitStrategy

logger = logging.getLogger("rate_limiter.convex")

async def batch_write_usage_to_convex(usage_dict, return_failed_keys: bool = False):
    """
    Write a batch of usage counters to Convex. usage_dict is {rate_limit_key: count}.
    Each key is in the format 'ratelimit:user_id:date'.
    If return_failed_keys is True, returns a list of keys that failed to write.
    """
    from app.convex_toolkit.api.rate_limit import add_rate_limit_request
    import time
    failed_keys = []
    for key, count in usage_dict.items():
        try:
            # For each count, add that many timestamps (simulate N requests)
            now = time.time()
            for _ in range(count):
                await add_rate_limit_request(key.replace("ratelimit:", ""), now)
        except Exception as e:
            logger.error(f"Failed to batch write usage for {key} to Convex: {e}")
            failed_keys.append(key)
    if failed_keys:
        logger.warning(f"Failed to write usage for keys: {failed_keys}")
    if return_failed_keys:
        return failed_keys

async def get_usage_from_convex(user_id: str, date: str):
    """
    Retrieve usage for a user/date from Convex. Returns count.
    """
    from app.convex_toolkit.api.rate_limit import get_rate_limit_data
    import time
    window_start = time.time() - 60*60*24  # last 24h
    key = f"ratelimit:{user_id}:{date}"
    try:
        timestamps = await get_rate_limit_data(f"{user_id}:{date}", window_start)
        return len(timestamps) if timestamps else 0
    except Exception as e:
        logger.error(f"Failed to fetch usage for {key} from Convex: {e}")
        return 0
