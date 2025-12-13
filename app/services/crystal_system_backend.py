"""
Backend-specific Crystal OS System Backend.

Uses backend's Convex toolkit and Redis client for system persistence.
This is the integration layer between Crystal OS and backend infrastructure.

●module|services.crystal_system_backend|frame:Ω:CONSTRUCTION|pattern:PT:2|law:L:II
→purpose|backend_integration_for_crystal_os|pattern:backend_to_convex_bridge
→uses|backend_convex_toolkit|backend_redis_client
"""

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class BackendConvexSystemBackend:
    """
    Backend-specific Convex system persistence backend.
    
    Uses backend's Convex toolkit (call_convex_api) instead of direct HTTP calls.
    Follows Pattern 2: Backend-to-Convex Bridge.
    
    Example:
        >>> from app.services.crystal_system_backend import BackendConvexSystemBackend
        >>> backend = BackendConvexSystemBackend()
        >>> await backend.save_system("user123:chat", system_data)
        >>> system_data = await backend.load_system("user123:chat")
    """
    
    async def load_system(self, system_key: str) -> Optional[Dict[str, Any]]:
        """
        Load system data from Convex using backend toolkit.
        
        Args:
            system_key: Unique identifier (format: "user_id:agent_type")
            
        Returns:
            System data dictionary if found, None otherwise
        """
        if not system_key or not system_key.strip():
            return None
        
        try:
            from app.convex_toolkit.api.base import call_convex_api
            from app.convex_toolkit.convex_response_handler import unwrap_convex_response
            
            # Use query endpoint for read operations
            response = await call_convex_api(
                path="api/crystalSystems/getSystem",
                method="GET",
                args={"systemKey": system_key}
            )
            
            unwrapped = unwrap_convex_response(response, context="getSystem")
            
            if unwrapped.success and unwrapped.data:
                logger.debug(f"Loaded system for key '{system_key}' from Convex")
                return unwrapped.data
            else:
                logger.debug(f"No saved system found for key '{system_key}'")
                return None
                
        except Exception as e:
            logger.warning(f"Failed to load system for key '{system_key}': {e}")
            return None
    
    async def save_system(self, system_key: str, system_data: Dict[str, Any]) -> None:
        """
        Save system data to Convex using backend toolkit.
        
        Args:
            system_key: Unique identifier (format: "user_id:agent_type")
            system_data: System data dictionary to persist (contains config, memory, evolution)
        """
        if not system_key or not system_key.strip():
            raise ValueError("system_key cannot be empty")
        
        # Extract userId and agentType from system_key (format: "user_id:agent_type")
        parts = system_key.split(":", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid system_key format: {system_key}. Expected 'user_id:agent_type'")
        user_id, agent_type = parts
        
        try:
            from app.convex_toolkit.api.base import call_convex_api
            from app.convex_toolkit.convex_response_handler import unwrap_convex_response
            
            # Build systemData payload matching Convex validator (crystalSystemCreateValidator)
            # Required fields: systemKey, userId, agentType, config
            # Optional fields: memory, evolution
            system_data_payload = {
                "systemKey": system_key,
                "userId": user_id,
                "agentType": agent_type,
                "config": system_data.get("config", {}),
                "memory": system_data.get("memory"),
                "evolution": system_data.get("evolution"),
            }
            
            response = await call_convex_api(
                path="api/crystalSystems/saveSystem",
                method="POST",
                args={
                    "systemKey": system_key,
                    "systemData": system_data_payload
                }
            )
            
            unwrapped = unwrap_convex_response(response, context="saveSystem")
            
            if not unwrapped.success:
                raise ValueError(f"Convex mutation failed: {unwrapped.error}")
            
            logger.debug(f"Saved system for key '{system_key}' to Convex")
            
        except Exception as e:
            logger.error(f"Failed to save system for key '{system_key}': {e}")
            raise
    
    async def delete_system(self, system_key: str) -> None:
        """
        Delete system data from Convex.
        
        Args:
            system_key: Unique identifier (format: "user_id:agent_type")
        """
        if not system_key or not system_key.strip():
            raise ValueError("system_key cannot be empty")
        
        try:
            from app.convex_toolkit.api.base import call_convex_api
            from app.convex_toolkit.convex_response_handler import unwrap_convex_response
            
            response = await call_convex_api(
                path="api/crystalSystems/deleteSystem",
                method="POST",
                args={"systemKey": system_key}
            )
            
            unwrapped = unwrap_convex_response(response, context="deleteSystem")
            
            if not unwrapped.success:
                raise ValueError(f"Convex mutation failed: {unwrapped.error}")
            
            logger.debug(f"Deleted system for key '{system_key}' from Convex")
            
        except Exception as e:
            logger.error(f"Failed to delete system for key '{system_key}': {e}")
            raise


class BackendRedisSystemBackend:
    """
    Backend-specific Redis system persistence backend.
    
    Uses backend's Redis client (get_redis_client) instead of creating new connection.
    Follows LAW VIII: Redis Timeout Hierarchy.
    
    Example:
        >>> from app.services.crystal_system_backend import BackendRedisSystemBackend
        >>> backend = BackendRedisSystemBackend()
        >>> await backend.save_system("user123:chat", system_data)
        >>> system_data = await backend.load_system("user123:chat")
    """
    
    def __init__(self, ttl_seconds: Optional[int] = None, key_prefix: str = "crystal_system:"):
        """
        Initialize Redis system persistence backend.
        
        Args:
            ttl_seconds: Optional time-to-live in seconds (default: None, no expiry)
            key_prefix: Key prefix for Redis keys (default: "crystal_system:")
        """
        self.ttl_seconds = ttl_seconds
        self.key_prefix = key_prefix
        logger.debug(f"BackendRedisSystemBackend initialized: TTL: {self.ttl_seconds}s")
    
    def _get_key(self, system_key: str) -> str:
        """Get Redis key for system."""
        return f"{self.key_prefix}{system_key}"
    
    async def load_system(self, system_key: str) -> Optional[Dict[str, Any]]:
        """
        Load system data from Redis using backend client.
        
        Args:
            system_key: Unique identifier (format: "user_id:agent_type")
            
        Returns:
            System data dictionary if found, None otherwise
        """
        if not system_key or not system_key.strip():
            return None
        
        try:
            import json
            from app.rate_limiter.redis_client import get_redis_client
            
            client = await get_redis_client()
            if not client:
                logger.warning("Redis client not available, cannot load system")
                return None
            
            key = self._get_key(system_key)
            data_json = await client.get(key)
            
            if not data_json:
                logger.debug(f"No saved system found for key '{system_key}'")
                return None
            
            data = json.loads(data_json)
            logger.debug(f"Loaded system for key '{system_key}' from Redis")
            return data
            
        except Exception as e:
            logger.warning(f"Failed to load system for key '{system_key}': {e}")
            return None
    
    async def save_system(self, system_key: str, system_data: Dict[str, Any]) -> None:
        """
        Save system data to Redis using backend client.
        
        Args:
            system_key: Unique identifier (format: "user_id:agent_type")
            system_data: System data dictionary to persist
        """
        if not system_key or not system_key.strip():
            raise ValueError("system_key cannot be empty")
        
        try:
            import json
            from app.rate_limiter.redis_client import get_redis_client
            
            client = await get_redis_client()
            if not client:
                raise ValueError("Redis client not available, cannot save system")
            
            key = self._get_key(system_key)
            data_json = json.dumps(system_data, ensure_ascii=False)
            
            if self.ttl_seconds:
                await client.setex(key, self.ttl_seconds, data_json)
            else:
                await client.set(key, data_json)
            
            logger.debug(f"Saved system for key '{system_key}' to Redis (TTL: {self.ttl_seconds}s)")
            
        except Exception as e:
            logger.error(f"Failed to save system for key '{system_key}': {e}")
            raise
    
    async def delete_system(self, system_key: str) -> None:
        """
        Delete system data from Redis.
        
        Args:
            system_key: Unique identifier (format: "user_id:agent_type")
        """
        if not system_key or not system_key.strip():
            raise ValueError("system_key cannot be empty")
        
        try:
            from app.rate_limiter.redis_client import get_redis_client
            
            client = await get_redis_client()
            if not client:
                raise ValueError("Redis client not available, cannot delete system")
            
            key = self._get_key(system_key)
            await client.delete(key)
            
            logger.debug(f"Deleted system for key '{system_key}' from Redis")
            
        except Exception as e:
            logger.error(f"Failed to delete system for key '{system_key}': {e}")
            raise

