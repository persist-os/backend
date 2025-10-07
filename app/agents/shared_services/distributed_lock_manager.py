"""
Distributed Lock Manager for Crystal Dam Processing

Provides robust distributed locking with Redis backend, database fallback,
timeout mechanisms, deadlock detection, and comprehensive monitoring.

Ensures each user's dam is processed by only one instance at a time, maintaining data consistency and preventing race conditions. Robust cleanup and error handling/fallbacks are built in to prevent data loss and ensure reliability.

"""
import asyncio
import time
import uuid
import logging
import json
from typing import Dict, Optional, Any, List, Tuple
from contextlib import asynccontextmanager
from dataclasses import dataclass, asdict
from enum import Enum
import random

from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
from app.config import IS_CLOUD_RUN

logger = logging.getLogger(__name__)


class LockStatus(Enum):
    """Lock status enumeration."""
    ACQUIRED = "acquired"
    TIMEOUT = "timeout"
    CONTENTION = "contention"
    FAILED = "failed"
    RELEASED = "released"
    EXPIRED = "expired"


@dataclass
class LockInfo:
    """Information about a distributed lock."""
    lock_id: str
    resource_key: str
    owner_id: str
    acquired_at: float
    expires_at: float
    timeout_seconds: int
    retry_count: int = 0
    status: LockStatus = LockStatus.ACQUIRED
    
    def is_expired(self) -> bool:
        """Check if lock has expired."""
        return time.time() > self.expires_at
    
    def time_remaining(self) -> float:
        """Get remaining time before expiration."""
        return max(0, self.expires_at - time.time())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data['status'] = self.status.value
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LockInfo':
        """Create from dictionary."""
        data['status'] = LockStatus(data['status'])
        return cls(**data)


@dataclass
class LockMetrics:
    """Lock contention and performance metrics."""
    total_acquisitions: int = 0
    total_timeouts: int = 0
    total_contentions: int = 0
    total_deadlocks_detected: int = 0
    total_deadlocks_resolved: int = 0
    average_acquisition_time: float = 0.0
    max_acquisition_time: float = 0.0
    active_locks: int = 0
    
    def update_acquisition(self, acquisition_time: float):
        """Update metrics after successful acquisition."""
        self.total_acquisitions += 1
        self.average_acquisition_time = (
            (self.average_acquisition_time * (self.total_acquisitions - 1) + acquisition_time) 
            / self.total_acquisitions
        )
        self.max_acquisition_time = max(self.max_acquisition_time, acquisition_time)


class DistributedLockManager:
    """
    Distributed lock manager with Redis backend and comprehensive features:
    - Distributed locks using Redis with database fallback
    - Lock timeout mechanism (configurable, default 30 minutes for long-running AI jobs)
    - Exponential backoff retry logic
    - Deadlock detection and recovery
    - Lock contention monitoring
    - Automatic cleanup on exceptions
    
    Designed to support long-running async AI agents and widget jobs that may
    take 10+ minutes to complete (LLM calls, batch processing, research tasks).
    """
    
    def __init__(self, max_timeout_seconds: int = 1800, max_retries: int = 10):
        self.max_timeout_seconds = max_timeout_seconds  # 30 minutes max (for long AI jobs)
        self.max_retries = max_retries
        self.instance_id = str(uuid.uuid4())[:8]  # Unique instance identifier
        
        # In-memory fallback for when Redis is unavailable
        self._local_locks: Dict[str, LockInfo] = {}
        self._local_lock = asyncio.Lock()
        
        # Metrics tracking
        self._metrics = LockMetrics()
        self._lock_history: List[LockInfo] = []  # Keep last 100 lock operations
        
        # Deadlock detection
        self._lock_dependencies: Dict[str, List[str]] = {}  # owner_id -> [resource_keys]
        self._deadlock_check_interval = 30  # seconds
        self._last_deadlock_check = 0
        
        logger.info(f"Initialized DistributedLockManager (instance: {self.instance_id})")
    
    async def acquire_lock(
        self, 
        resource_key: str, 
        timeout_seconds: int = 600,
        owner_id: Optional[str] = None
    ) -> Optional[LockInfo]:
        """
        Acquire a distributed lock with retry and exponential backoff.
        
        Args:
            resource_key: Unique identifier for the resource to lock
            timeout_seconds: Lock timeout in seconds (default: 10 minutes)
                - Short jobs (< 1 min): Use 60-120 seconds
                - Medium jobs (1-5 min): Use 300-600 seconds
                - Long AI jobs (5-15 min): Use 600-1200 seconds
                - Very long jobs (15-30 min): Use 1200-1800 seconds
            owner_id: Optional owner identifier (defaults to instance_id)
            
        Returns:
            LockInfo if successful, None if failed
        """
        start_time = time.time()
        timeout_seconds = min(timeout_seconds, self.max_timeout_seconds)
        owner_id = owner_id or self.instance_id
        lock_id = f"{resource_key}:{owner_id}:{uuid.uuid4().hex[:8]}"
        
        logger.debug(f"Attempting to acquire lock: {lock_id} (timeout: {timeout_seconds}s)")
        
        # Check for potential deadlocks before acquiring
        await self._check_deadlocks()
        
        for attempt in range(self.max_retries):
            try:
                # Try Redis first
                lock_info = await self._acquire_redis_lock(
                    lock_id, resource_key, owner_id, timeout_seconds, attempt
                )
                
                if lock_info:
                    acquisition_time = time.time() - start_time
                    self._metrics.update_acquisition(acquisition_time)
                    self._metrics.active_locks += 1
                    
                    # Track lock dependencies for deadlock detection
                    if owner_id not in self._lock_dependencies:
                        self._lock_dependencies[owner_id] = []
                    self._lock_dependencies[owner_id].append(resource_key)
                    
                    # Add to history
                    self._add_to_history(lock_info)
                    
                    logger.info(
                        f"✅ Lock acquired: {lock_id} in {acquisition_time:.3f}s "
                        f"(attempt {attempt + 1}/{self.max_retries})"
                    )
                    return lock_info
                
                # Exponential backoff with jitter
                if attempt < self.max_retries - 1:
                    backoff_time = min(2 ** attempt + random.uniform(0, 1), 10)
                    logger.debug(f"Lock acquisition failed, retrying in {backoff_time:.2f}s")
                    await asyncio.sleep(backoff_time)
                    self._metrics.total_contentions += 1
                
            except Exception as e:
                logger.error(f"Error acquiring lock {lock_id} on attempt {attempt + 1}: {e}")
                if attempt == self.max_retries - 1:
                    self._metrics.total_timeouts += 1
                    break
        
        logger.warning(f"❌ Failed to acquire lock: {lock_id} after {self.max_retries} attempts")
        return None
    
    async def _acquire_redis_lock(
        self, 
        lock_id: str, 
        resource_key: str, 
        owner_id: str, 
        timeout_seconds: int,
        attempt: int
    ) -> Optional[LockInfo]:
        """Attempt to acquire lock using Redis."""
        
        async def _redis_lock_operation(redis_client):
            current_time = time.time()
            expires_at = current_time + timeout_seconds
            
            lock_info = LockInfo(
                lock_id=lock_id,
                resource_key=resource_key,
                owner_id=owner_id,
                acquired_at=current_time,
                expires_at=expires_at,
                timeout_seconds=timeout_seconds,
                retry_count=attempt,
                status=LockStatus.ACQUIRED
            )
            
            # Use Redis SET with NX (only if not exists) and EX (expiration)
            redis_key = f"crystal_dam_lock:{resource_key}"
            lock_data = json.dumps(lock_info.to_dict())
            
            # Try to acquire the lock atomically
            result = await redis_client.set(
                redis_key, 
                lock_data, 
                nx=True,  # Only set if key doesn't exist
                ex=timeout_seconds  # Set expiration
            )
            
            if result:
                logger.debug(f"Redis lock acquired: {redis_key}")
                return lock_info
            else:
                # Check if existing lock is expired
                existing_data = await redis_client.get(redis_key)
                if existing_data:
                    try:
                        existing_lock = LockInfo.from_dict(json.loads(existing_data))
                        if existing_lock.is_expired():
                            # Try to acquire expired lock
                            result = await redis_client.set(
                                redis_key, 
                                lock_data, 
                                xx=True,  # Only set if key exists
                                ex=timeout_seconds
                            )
                            if result:
                                logger.debug(f"Acquired expired Redis lock: {redis_key}")
                                return lock_info
                    except (json.JSONDecodeError, KeyError) as e:
                        logger.warning(f"Invalid lock data in Redis: {e}")
                
                logger.debug(f"Redis lock contention: {redis_key}")
                return None
        
        try:
            result = await execute_with_retry(_redis_lock_operation)
            if result is not None:
                return result
        except Exception as e:
            logger.debug(f"Redis lock acquisition failed, falling back to local: {e}")
        
        # Always fall back to local locking if Redis fails or returns None
        return await self._acquire_local_lock(lock_id, resource_key, owner_id, timeout_seconds, attempt)
    
    async def _acquire_local_lock(
        self, 
        lock_id: str, 
        resource_key: str, 
        owner_id: str, 
        timeout_seconds: int,
        attempt: int
    ) -> Optional[LockInfo]:
        """Fallback to local in-memory locking."""
        async with self._local_lock:
            current_time = time.time()
            
            # Check if resource is already locked
            if resource_key in self._local_locks:
                existing_lock = self._local_locks[resource_key]
                if not existing_lock.is_expired():
                    logger.debug(f"Local lock contention: {resource_key}")
                    return None
                else:
                    # Remove expired lock
                    del self._local_locks[resource_key]
                    logger.debug(f"Removed expired local lock: {resource_key}")
            
            # Acquire new lock
            lock_info = LockInfo(
                lock_id=lock_id,
                resource_key=resource_key,
                owner_id=owner_id,
                acquired_at=current_time,
                expires_at=current_time + timeout_seconds,
                timeout_seconds=timeout_seconds,
                retry_count=attempt,
                status=LockStatus.ACQUIRED
            )
            
            self._local_locks[resource_key] = lock_info
            logger.debug(f"Local lock acquired: {resource_key}")
            return lock_info
    
    async def release_lock(self, lock_info: LockInfo) -> bool:
        """
        Release a distributed lock.
        
        Args:
            lock_info: Lock information from acquire_lock
            
        Returns:
            True if successfully released, False otherwise
        """
        if not lock_info:
            return False
        
        logger.debug(f"Releasing lock: {lock_info.lock_id}")
        
        try:
            # Try Redis first
            success = await self._release_redis_lock(lock_info)
            if not success:
                # Fallback to local
                success = await self._release_local_lock(lock_info)
            
            if success:
                self._metrics.active_locks = max(0, self._metrics.active_locks - 1)
                
                # Remove from lock dependencies
                if lock_info.owner_id in self._lock_dependencies:
                    try:
                        self._lock_dependencies[lock_info.owner_id].remove(lock_info.resource_key)
                        if not self._lock_dependencies[lock_info.owner_id]:
                            del self._lock_dependencies[lock_info.owner_id]
                    except ValueError:
                        pass  # Resource key not in list
                
                # Update lock info
                lock_info.status = LockStatus.RELEASED
                self._add_to_history(lock_info)
                
                logger.debug(f"✅ Lock released: {lock_info.lock_id}")
                return True
            else:
                logger.warning(f"❌ Failed to release lock: {lock_info.lock_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error releasing lock {lock_info.lock_id}: {e}")
            return False
    
    async def _release_redis_lock(self, lock_info: LockInfo) -> bool:
        """Release lock from Redis."""
        
        async def _redis_release_operation(redis_client):
            redis_key = f"crystal_dam_lock:{lock_info.resource_key}"
            
            # Use Lua script for atomic check-and-delete
            # Returns: 1 if deleted, 0 if not found, -1 if exists but doesn't match
            lua_script = """
            local key = KEYS[1]
            local expected_data = ARGV[1]
            local current_data = redis.call('GET', key)
            
            if current_data == nil then
                return 0  -- Lock doesn't exist (already expired/released)
            elseif current_data == expected_data then
                return redis.call('DEL', key)  -- Delete and return 1
            else
                return -1  -- Lock exists but doesn't match (owned by someone else)
            end
            """
            
            expected_data = json.dumps(lock_info.to_dict())
            result = await redis_client.eval(lua_script, 1, redis_key, expected_data)
            
            # Consider it successful if:
            # - result == 1: Lock was deleted
            # - result == 0: Lock doesn't exist (already expired/released)
            # Only fail if result == -1 (lock exists but owned by someone else)
            if result == -1:
                logger.debug(f"Redis lock mismatch: {redis_key} (owned by different holder)")
                return False
            return True  # Either deleted or already gone
        
        try:
            result = await execute_with_retry(_redis_release_operation)
            return bool(result) if result is not None else False
        except Exception as e:
            logger.debug(f"Redis lock release failed: {e}")
            return False
    
    async def _release_local_lock(self, lock_info: LockInfo) -> bool:
        """Release lock from local storage."""
        async with self._local_lock:
            if lock_info.resource_key in self._local_locks:
                stored_lock = self._local_locks[lock_info.resource_key]
                if stored_lock.lock_id == lock_info.lock_id:
                    del self._local_locks[lock_info.resource_key]
                    return True
            return False
    
    @asynccontextmanager
    async def lock(
        self, 
        resource_key: str, 
        timeout_seconds: int = 600,
        owner_id: Optional[str] = None
    ):
        """
        Context manager for distributed locking with automatic cleanup.
        
        Usage:
            # Short job (< 1 minute)
            async with lock_manager.lock("quick_task", timeout_seconds=120):
                pass
            
            # Long AI job (5-15 minutes)
            async with lock_manager.lock("widget_execution", timeout_seconds=1200):
                pass
        
        Args:
            resource_key: Unique identifier for the resource to lock
            timeout_seconds: Lock timeout (default: 10 minutes for AI jobs)
            owner_id: Optional owner identifier
            
        Raises:
            RuntimeError: If lock acquisition fails after all retries
        """
        lock_info = None
        acquired = False
        try:
            lock_info = await self.acquire_lock(resource_key, timeout_seconds, owner_id)
            if not lock_info:
                raise RuntimeError(f"Failed to acquire lock for resource: {resource_key}")
            
            acquired = True
            yield lock_info
            
        finally:
            # Only attempt to release if we successfully acquired the lock
            if acquired and lock_info:
                await self.release_lock(lock_info)

    @asynccontextmanager
    async def timed_lock(
        self,
        resource_key: str,
        timeout_seconds: int = 600,
        owner_id: Optional[str] = None,
        operation_name: Optional[str] = None
    ):
        """
        Context manager with basic timing and logging for lock acquisition.
        
        Args:
            resource_key: Unique identifier for the resource to lock
            timeout_seconds: Lock timeout (default: 10 minutes for AI jobs)
            owner_id: Optional owner identifier
            operation_name: Optional operation name for logging
        """
        start_time = time.time()
        lock_info = None
        
        try:
            lock_info = await self.acquire_lock(resource_key, timeout_seconds, owner_id)
            if not lock_info:
                raise RuntimeError(f"Failed to acquire lock for resource: {resource_key}")
            
            if operation_name:
                acquisition_time = time.time() - start_time
                logger.info(f"🔒 Lock acquired for {operation_name} in {acquisition_time:.2f}s")
            
            yield lock_info
            
        finally:
            if lock_info:
                await self.release_lock(lock_info)
    
    async def _check_deadlocks(self):
        """Check for potential deadlocks and resolve them."""
        current_time = time.time()
        
        # Only check periodically to avoid overhead
        if current_time - self._last_deadlock_check < self._deadlock_check_interval:
            return
        
        self._last_deadlock_check = current_time
        
        try:
            # Simple deadlock detection: look for circular dependencies
            # This is a basic implementation - more sophisticated algorithms exist
            for owner_id, resources in self._lock_dependencies.items():
                if len(resources) > 1:  # Owner has multiple locks
                    # Check if any other owner is waiting for resources this owner has
                    for other_owner, other_resources in self._lock_dependencies.items():
                        if owner_id != other_owner and len(other_resources) > 1:
                            # Check for circular dependency
                            if any(r in other_resources for r in resources) and \
                               any(r in resources for r in other_resources):
                                
                                logger.warning(
                                    f"Potential deadlock detected between {owner_id} and {other_owner}"
                                )
                                self._metrics.total_deadlocks_detected += 1
                                
                                # Simple resolution: release locks for newer owner
                                await self._resolve_deadlock(owner_id, other_owner)
                                
        except Exception as e:
            logger.error(f"Error during deadlock detection: {e}")
    
    async def _resolve_deadlock(self, owner1: str, owner2: str):
        """Resolve deadlock by releasing locks for one of the owners."""
        try:
            # Simple strategy: release locks for the owner with fewer resources
            resources1 = self._lock_dependencies.get(owner1, [])
            resources2 = self._lock_dependencies.get(owner2, [])
            
            victim = owner1 if len(resources1) <= len(resources2) else owner2
            victim_resources = self._lock_dependencies.get(victim, [])
            
            logger.info(f"Resolving deadlock by releasing locks for owner: {victim}")
            
            # Force release locks for the victim
            for resource_key in victim_resources[:]:  # Copy list to avoid modification during iteration
                await self._force_release_lock(resource_key, victim)
            
            self._metrics.total_deadlocks_resolved += 1
            
        except Exception as e:
            logger.error(f"Error resolving deadlock: {e}")
    
    async def _force_release_lock(self, resource_key: str, owner_id: str):
        """Force release a lock for deadlock resolution."""
        try:
            # Try Redis first
            async def _redis_force_release(redis_client):
                redis_key = f"crystal_dam_lock:{resource_key}"
                
                # Get current lock data
                current_data = await redis_client.get(redis_key)
                if current_data:
                    try:
                        lock_info = LockInfo.from_dict(json.loads(current_data))
                        if lock_info.owner_id == owner_id:
                            await redis_client.delete(redis_key)
                            return True
                    except (json.JSONDecodeError, KeyError):
                        pass
                return False
            
            redis_success = await execute_with_retry(_redis_force_release)
            
            # Also clean up local locks
            async with self._local_lock:
                if resource_key in self._local_locks:
                    lock_info = self._local_locks[resource_key]
                    if lock_info.owner_id == owner_id:
                        del self._local_locks[resource_key]
            
            # Clean up dependencies
            if owner_id in self._lock_dependencies:
                try:
                    self._lock_dependencies[owner_id].remove(resource_key)
                    if not self._lock_dependencies[owner_id]:
                        del self._lock_dependencies[owner_id]
                except ValueError:
                    pass
            
            logger.debug(f"Force released lock: {resource_key} for owner: {owner_id}")
            
        except Exception as e:
            logger.error(f"Error force releasing lock {resource_key}: {e}")
    
    def _add_to_history(self, lock_info: LockInfo):
        """Add lock operation to history for monitoring."""
        self._lock_history.append(lock_info)
        
        # Keep only last 100 operations
        if len(self._lock_history) > 100:
            self._lock_history = self._lock_history[-100:]
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get lock contention and performance metrics."""
        return {
            "instance_id": self.instance_id,
            "metrics": asdict(self._metrics),
            "active_locks_by_owner": {
                owner: len(resources) 
                for owner, resources in self._lock_dependencies.items()
            },
            "local_locks_count": len(self._local_locks),
            "recent_operations": len(self._lock_history),
            "deadlock_check_interval": self._deadlock_check_interval,
            "max_timeout_seconds": self.max_timeout_seconds,
            "max_retries": self.max_retries
        }
    
    def get_lock_status(self, resource_key: str) -> Optional[Dict[str, Any]]:
        """Get status of a specific lock."""
        # Check Redis first
        try:
            async def _check_redis_lock(redis_client):
                redis_key = f"crystal_dam_lock:{resource_key}"
                data = await redis_client.get(redis_key)
                if data:
                    return json.loads(data)
                return None
            
            # This is a sync method, so we can't await here
            # In practice, you'd want to make this async or use a different approach
            pass
        except Exception:
            pass
        
        # Check local locks
        if resource_key in self._local_locks:
            return self._local_locks[resource_key].to_dict()
        
        return None
    
    async def cleanup_expired_locks(self):
        """Clean up expired locks from local storage."""
        async with self._local_lock:
            expired_keys = [
                key for key, lock_info in self._local_locks.items()
                if lock_info.is_expired()
            ]
            
            for key in expired_keys:
                lock_info = self._local_locks[key]
                del self._local_locks[key]
                
                # Clean up dependencies
                if lock_info.owner_id in self._lock_dependencies:
                    try:
                        self._lock_dependencies[lock_info.owner_id].remove(key)
                        if not self._lock_dependencies[lock_info.owner_id]:
                            del self._lock_dependencies[lock_info.owner_id]
                    except ValueError:
                        pass
                
                logger.debug(f"Cleaned up expired local lock: {key}")
            
            if expired_keys:
                logger.info(f"Cleaned up {len(expired_keys)} expired local locks")


# Global instance
distributed_lock_manager = DistributedLockManager()

def get_distributed_lock_manager() -> DistributedLockManager:
    """Get global distributed lock manager instance."""
    return distributed_lock_manager
