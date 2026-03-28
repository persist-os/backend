"""Redis pub/sub wrapper for lattice measurement broadcasting."""

import asyncio
import json
import logging
import os
from typing import AsyncIterator, List, Optional
import redis.asyncio as redis
from redis.exceptions import RedisError, ConnectionError, TimeoutError

from app.lattice.models.measurement import Measurement
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)

# Feature flag: VN_ENABLED (default: False - VN encoding disabled)
VN_ENABLED = os.getenv("VN_ENABLED", "false").lower() == "true"


class RedisPubSubWrapper:
    """
    Redis pub/sub wrapper for inter-agent measurement broadcasting.
    
    Reuses existing Redis connection pool from rate_limiter/redis_client.py.
    Provides async pub/sub operations with graceful degradation.
    """
    
    def __init__(self):
        """Initialize wrapper (lazy connection on first use)."""
        self._pubsub: Optional[redis.client.PubSub] = None
        self._subscribed_channels: set[str] = set()
        self._subscription_lock = asyncio.Lock()
    
    async def _get_pubsub(self) -> Optional[redis.client.PubSub]:  # type: ignore
        """Get or create pub/sub client using existing Redis pool."""
        if self._pubsub is not None:
            return self._pubsub
        
        redis_client = await get_redis_client()
        if not redis_client:
            logger.warning("[LATTICE_PUBSUB] Redis client unavailable, pub/sub operations disabled")
            return None
        
        try:
            self._pubsub = redis_client.pubsub()
            logger.debug("[LATTICE_PUBSUB] Created pub/sub client")
            return self._pubsub
        except Exception as e:
            logger.error(f"[LATTICE_PUBSUB] Failed to create pub/sub client: {e}", exc_info=True)
            return None
    
    async def publish_measurement(self, channel: str, measurement: Measurement) -> bool:
        """
        Publish measurement to Redis channel.
        
        Args:
            channel: Redis channel name (format: `lattice:measurement:{agent_type}:{conversation_id}`)
            measurement: Measurement instance to publish
            
        Returns:
            bool: True if published successfully, False otherwise (graceful degradation)
        """
        redis_client = await get_redis_client()
        if not redis_client:
            logger.warning(f"[LATTICE_PUBSUB] Cannot publish to {channel}: Redis unavailable")
            return False
        
        # Health check before publish
        try:
            await redis_client.ping()
        except Exception as e:
            logger.warning(f"[LATTICE_PUBSUB] Redis health check failed: {e}")
            return False
        
        async def _publish_operation(client: redis.Redis) -> int:
            """Publish measurement as JSON or VN string."""
            if VN_ENABLED:
                # Use VN encoding for phonon communication
                measurement_vn = measurement.to_vn()
                subscribers = await client.publish(channel, measurement_vn)
                logger.debug(
                    f"[LATTICE_PUBSUB] Published VN measurement {measurement.measurement_id} to {channel} "
                    f"({subscribers} subscribers)"
                )
            else:
                # Use JSON encoding (backward compatible)
                measurement_json = json.dumps(measurement.model_dump())
                subscribers = await client.publish(channel, measurement_json)
                logger.debug(
                    f"[LATTICE_PUBSUB] Published JSON measurement {measurement.measurement_id} to {channel} "
                    f"({subscribers} subscribers)"
                )
            logger.info(
                f"[LATTICE_PUBSUB] Published measurement {measurement.measurement_id} to {channel} "
                f"({subscribers} subscribers)"
            )
            return subscribers
        
        try:
            result = await execute_with_retry(_publish_operation, client=redis_client, max_retries=2)
            if result is None:
                logger.warning(f"[LATTICE_PUBSUB] Failed to publish measurement {measurement.measurement_id} to {channel}")
                return False
            return True
        except Exception as e:
            logger.error(f"[LATTICE_PUBSUB] Error publishing measurement to {channel}: {e}", exc_info=True)
            return False
    
    async def subscribe_to_channels(self, channels: List[str]) -> AsyncIterator[Measurement]:
        """
        Subscribe to Redis channels and yield measurements as they arrive.
        
        Args:
            channels: List of channel names to subscribe to
            
        Yields:
            Measurement: Measurements received from subscribed channels
            
        Note:
            This is an async iterator that runs indefinitely. Use with `async for` loop.
            Unsubscribe by calling `unsubscribe_from_channels()`.
        """
        pubsub = await self._get_pubsub()
        if not pubsub:
            logger.warning("[LATTICE_PUBSUB] Cannot subscribe: Redis unavailable")
            return
        
        async with self._subscription_lock:
            # Subscribe to new channels
            new_channels = [ch for ch in channels if ch not in self._subscribed_channels]
            if new_channels:
                try:
                    await pubsub.subscribe(*new_channels)
                    self._subscribed_channels.update(new_channels)
                    logger.info(f"[LATTICE_PUBSUB] Subscribed to channels: {new_channels}")
                except Exception as e:
                    logger.error(f"[LATTICE_PUBSUB] Failed to subscribe to channels {new_channels}: {e}", exc_info=True)
                    return
        
        # Listen for messages
        try:
            while True:
                try:
                    # Get message with timeout (prevents infinite blocking)
                    message = await asyncio.wait_for(pubsub.get_message(timeout=1.0), timeout=2.0)
                    
                    if message is None:
                        # Timeout - continue loop (allows checking for shutdown)
                        continue
                    
                    # Handle subscription confirmation messages
                    if message["type"] == "subscribe":
                        logger.debug(f"[LATTICE_PUBSUB] Subscription confirmed: {message['channel']}")
                        continue
                    
                    # Handle unsubscribe confirmation
                    if message["type"] == "unsubscribe":
                        logger.debug(f"[LATTICE_PUBSUB] Unsubscribe confirmed: {message['channel']}")
                        continue
                    
                    # Handle actual data messages
                    if message["type"] == "message":
                        channel = message["channel"].decode() if isinstance(message["channel"], bytes) else message["channel"]
                        data = message["data"].decode() if isinstance(message["data"], bytes) else message["data"]
                        
                        try:
                            # Detect format: VN (starts with ●) or JSON (starts with {)
                            if data.startswith("●"):
                                # VN-encoded phonon - decode to Measurement
                                measurement = Measurement.from_vn(data)
                                logger.debug(
                                    f"[LATTICE_PUBSUB] Received VN measurement {measurement.measurement_id} "
                                    f"from '{measurement.source_agent}' via channel '{channel}'"
                                )
                            else:
                                # JSON-encoded measurement (backward compatible)
                                measurement_dict = json.loads(data)
                                measurement = Measurement.model_validate(measurement_dict)
                                logger.debug(
                                    f"[LATTICE_PUBSUB] Received JSON measurement {measurement.measurement_id} "
                                    f"from '{measurement.source_agent}' via channel '{channel}'"
                                )
                            
                            logger.info(
                                f"[LATTICE_PUBSUB] Received measurement {measurement.measurement_id} "
                                f"from '{measurement.source_agent}' via channel '{channel}'"
                            )
                            yield measurement
                        except json.JSONDecodeError as e:
                            logger.error(f"[LATTICE_PUBSUB] Invalid JSON in message from {channel}: {e}")
                            continue
                        except ValueError as e:
                            logger.error(f"[LATTICE_PUBSUB] Invalid VN format in message from {channel}: {e}")
                            continue
                        except Exception as e:
                            logger.error(f"[LATTICE_PUBSUB] Failed to parse measurement from {channel}: {e}", exc_info=True)
                            continue
                
                except asyncio.TimeoutError:
                    # Timeout is expected - continue loop
                    continue
                except Exception as e:
                    logger.error(f"[LATTICE_PUBSUB] Error receiving message: {e}", exc_info=True)
                    # Wait before retrying to avoid tight loop
                    await asyncio.sleep(1.0)
        
        except asyncio.CancelledError:
            logger.info("[LATTICE_PUBSUB] Subscription cancelled")
            raise
        except Exception as e:
            logger.error(f"[LATTICE_PUBSUB] Fatal error in subscription loop: {e}", exc_info=True)
            raise
    
    async def unsubscribe_from_channels(self, channels: List[str]) -> bool:
        """
        Unsubscribe from Redis channels.
        
        Args:
            channels: List of channel names to unsubscribe from
            
        Returns:
            bool: True if unsubscribed successfully, False otherwise
        """
        pubsub = await self._get_pubsub()
        if not pubsub:
            logger.warning("[LATTICE_PUBSUB] Cannot unsubscribe: Redis unavailable")
            return False
        
        async with self._subscription_lock:
            # Only unsubscribe from channels we're actually subscribed to
            channels_to_unsubscribe = [ch for ch in channels if ch in self._subscribed_channels]
            if not channels_to_unsubscribe:
                logger.debug(f"[LATTICE_PUBSUB] No active subscriptions to unsubscribe from: {channels}")
                return True
            
            try:
                await pubsub.unsubscribe(*channels_to_unsubscribe)
                self._subscribed_channels.difference_update(channels_to_unsubscribe)
                logger.info(f"[LATTICE_PUBSUB] Unsubscribed from channels: {channels_to_unsubscribe}")
                return True
            except Exception as e:
                logger.error(f"[LATTICE_PUBSUB] Failed to unsubscribe from channels {channels_to_unsubscribe}: {e}", exc_info=True)
                return False
    
    async def close(self) -> None:
        """Close pub/sub connection and cleanup."""
        async with self._subscription_lock:
            if self._pubsub:
                try:
                    # Unsubscribe from all channels
                    if self._subscribed_channels:
                        await self._pubsub.unsubscribe()
                        self._subscribed_channels.clear()
                    
                    await self._pubsub.close()
                    logger.debug("[LATTICE_PUBSUB] Closed pub/sub connection")
                except Exception as e:
                    logger.warning(f"[LATTICE_PUBSUB] Error closing pub/sub: {e}")
                finally:
                    self._pubsub = None


# Singleton instance (lazy initialization)
_pubsub_wrapper: Optional[RedisPubSubWrapper] = None
_wrapper_lock = asyncio.Lock()


async def get_pubsub_wrapper() -> Optional[RedisPubSubWrapper]:
    """Get singleton pub/sub wrapper instance."""
    global _pubsub_wrapper
    
    if _pubsub_wrapper is not None:
        return _pubsub_wrapper
    
    async with _wrapper_lock:
        if _pubsub_wrapper is None:
            _pubsub_wrapper = RedisPubSubWrapper()
        return _pubsub_wrapper


# Convenience functions matching blueprint API
async def publish_measurement(channel: str, measurement: Measurement) -> bool:
    """Publish measurement to channel (convenience function)."""
    wrapper = await get_pubsub_wrapper()
    if not wrapper:
        return False
    return await wrapper.publish_measurement(channel, measurement)


async def subscribe_to_channels(channels: List[str]) -> AsyncIterator[Measurement]:
    """Subscribe to channels and yield measurements (convenience function)."""
    wrapper = await get_pubsub_wrapper()
    if not wrapper:
        return
    async for measurement in wrapper.subscribe_to_channels(channels):
        yield measurement


async def unsubscribe_from_channels(channels: List[str]) -> bool:
    """Unsubscribe from channels (convenience function)."""
    wrapper = await get_pubsub_wrapper()
    if not wrapper:
        return False
    return await wrapper.unsubscribe_from_channels(channels)

