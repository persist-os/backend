"""
Stripe Usage Retry Queue and Worker
- Uses Redis as a persistent queue for failed Stripe usage events
- Background worker retries events with exponential backoff
- Logs all activity for observability
"""
import asyncio
import json
import time
import logging
from typing import Dict, Any
import redis.asyncio as redis
from app.subscription.usage.stripe_usage import report_usage
from app.config import REDIS_HOST, REDIS_PORT, REDIS_ENABLED

logger = logging.getLogger("stripe_usage_retry")

RETRY_QUEUE_KEY = "stripe_usage_retry_queue"
MAX_RETRY_ATTEMPTS = 5
BASE_BACKOFF_SECONDS = 15

async def enqueue_failed_usage(redis_client: redis.Redis, usage_event: Dict[str, Any]):
    """
    Add a failed Stripe usage event to the Redis retry queue.
    """
    await redis_client.rpush(RETRY_QUEUE_KEY, json.dumps(usage_event))
    logger.info(f"Enqueued failed Stripe usage event for retry: {usage_event}")

async def dequeue_usage_event(redis_client: redis.Redis):
    """
    Pop a usage event from the queue (FIFO).
    """
    event = await redis_client.lpop(RETRY_QUEUE_KEY)
    return json.loads(event) if event else None

async def stripe_usage_retry_worker(redis_client: redis.Redis, shutdown_event: asyncio.Event = None):
    """
    Background worker to retry failed Stripe usage events.
    Only handles Stripe overage reporting, not usage logging to Convex.
    """
    logger.info("Stripe usage retry worker started.")
    while True:
        try:
            usage_event = await dequeue_usage_event(redis_client)
            if usage_event:
                attempts = usage_event.get("attempts", 0)
                try:
                    # Only handle Stripe overage reporting, not usage logging
                    await report_usage(
                        usage_event["user_id"],
                        usage_event.get("meter_name", "api_requests"),
                        usage_event.get("quantity", 1),
                        usage_event.get("timestamp")
                    )
                    logger.info(f"Successfully retried Stripe usage event: {usage_event}")
                except Exception as e:
                    attempts += 1
                    if attempts < MAX_RETRY_ATTEMPTS:
                        backoff = BASE_BACKOFF_SECONDS * (2 ** (attempts - 1))
                        usage_event["attempts"] = attempts
                        logger.warning(f"Retry {attempts} for Stripe usage event failed, re-enqueueing with backoff {backoff}s: {e}")
                        await asyncio.sleep(backoff)
                        await enqueue_failed_usage(redis_client, usage_event)
                    else:
                        logger.error(f"Max retries reached for Stripe usage event, dropping: {usage_event}")
            else:
                # No events, sleep before checking again
                await asyncio.sleep(10)
        except Exception as e:
            logger.error(f"Stripe usage retry worker error: {e}")
            await asyncio.sleep(10)
        # Shutdown support
        if shutdown_event and shutdown_event.is_set():
            logger.info("Stripe usage retry worker shutting down.")
            break

async def get_retry_queue_length(redis_client: redis.Redis) -> int:
    return await redis_client.llen(RETRY_QUEUE_KEY)
