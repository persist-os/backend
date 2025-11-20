"""
Artifact Locking Service

Provides distributed locking for artifact updates to prevent race conditions.
Uses Redis for distributed locks and optimistic concurrency via version numbers.
"""
import asyncio
import logging
import threading
from typing import Optional
from contextlib import asynccontextmanager
from app.rate_limiter.redis_client import execute_with_retry
from app.services.safeguard_service import get_safeguard_service

logger = logging.getLogger(__name__)


class ArtifactLockService:
    """Manages distributed locks for artifact updates."""
    
    def __init__(self):
        self.lock_timeout = 30  # 30 seconds max lock hold time
        self.retry_delay = 0.1  # 100ms between retries
        self.max_retries = 50  # Max 5 seconds of retries
    
    def _get_lock_key(self, project_id: str, artifact_type: str) -> str:
        """Generate Redis key for artifact lock (legacy per-type locking)."""
        return f"artifact:lock:{project_id}:{artifact_type}"
    
    def _get_artifact_lock_key(self, artifact_id: str) -> str:
        """Generate Redis key for per-artifact lock (new per-artifact locking)."""
        return f"artifact:lock:{artifact_id}"
    
    async def acquire_lock(
        self,
        project_id: str,
        artifact_type: str,
        timeout: Optional[int] = None
    ) -> bool:
        """
        DEPRECATED: Use context manager `locked()` instead.
        
        This method is broken - lock is released immediately when function returns.
        The context manager exits as soon as this function returns, releasing the lock.
        
        Use instead:
            async with lock_service.locked(project_id, artifact_type):
                # Critical section - lock held here
                pass
        
        Args:
            project_id: Assignment ID
            artifact_type: Type of artifact being locked
            timeout: Lock timeout in seconds (default: 30s)
        
        Returns:
            True if lock acquired, False otherwise (but lock is immediately released!)
        """
        import warnings
        warnings.warn(
            "acquire_lock() is deprecated and broken. Use locked() context manager instead. "
            "The lock is released immediately when this function returns.",
            DeprecationWarning,
            stacklevel=2
        )
        
        lock_key = self._get_lock_key(project_id, artifact_type)
        timeout = timeout or self.lock_timeout
        
        # Use USS distributed locking (migrated from direct Redis SETNX)
        safeguard_service = await get_safeguard_service()
        
        try:
            # USS with_lock provides distributed locking with Redis backend
            # WARNING: Lock is released immediately when function returns!
            async with safeguard_service.with_lock(
                resource_key=lock_key,
                timeout_seconds=timeout,
                owner_id=f"{project_id}:{artifact_type}"
            ) as lock_info:
                logger.debug(
                    f"[ARTIFACT_LOCK] Acquired lock for {artifact_type} "
                    f"in assignment {project_id} (lock_id: {lock_info.lock_id})"
                )
                return True
        except Exception as e:
            logger.debug(
                f"[ARTIFACT_LOCK] Failed to acquire lock for {artifact_type} "
                f"in assignment {project_id}: {e}"
            )
            return False
    
    async def release_lock(self, project_id: str, artifact_type: str):
        """
        Release distributed lock for artifact (legacy per-type locking).
        
        Note: With USS locking, locks are automatically released when context manager exits.
        This method is kept for backward compatibility but USS handles cleanup automatically.
        """
        lock_key = self._get_lock_key(project_id, artifact_type)
        
        # USS automatically releases locks when context manager exits
        # This method is for backward compatibility only
        logger.debug(
            f"[ARTIFACT_LOCK] Lock release for {artifact_type} "
            f"in assignment {project_id} (handled automatically by USS)"
        )
    
    async def acquire_artifact_lock(
        self,
        artifact_id: str,
        timeout: Optional[int] = None
    ) -> bool:
        """
        DEPRECATED: Use context manager `locked_by_artifact_id()` instead.
        
        This method is broken - lock is released immediately when function returns.
        The context manager exits as soon as this function returns, releasing the lock.
        
        Use instead:
            async with lock_service.locked_by_artifact_id(artifact_id):
                # Critical section - lock held here
                pass
        
        CRITICAL: This enables true multi-widget collaboration by locking individual
        artifacts instead of artifact types. Multiple widgets can edit different
        artifacts concurrently.
        
        Args:
            artifact_id: Artifact ID (Convex ID)
            timeout: Lock timeout in seconds (default: 30s)
        
        Returns:
            True if lock acquired, False otherwise (but lock is immediately released!)
        """
        import warnings
        warnings.warn(
            "acquire_artifact_lock() is deprecated and broken. Use locked_by_artifact_id() context manager instead. "
            "The lock is released immediately when this function returns.",
            DeprecationWarning,
            stacklevel=2
        )
        
        lock_key = self._get_artifact_lock_key(artifact_id)
        timeout = timeout or self.lock_timeout
        
        # Use USS distributed locking (migrated from direct Redis SETNX)
        safeguard_service = await get_safeguard_service()
        
        try:
            # USS with_lock provides distributed locking with Redis backend
            # WARNING: Lock is released immediately when function returns!
            async with safeguard_service.with_lock(
                resource_key=lock_key,
                timeout_seconds=timeout,
                owner_id=f"artifact:{artifact_id}"
            ) as lock_info:
                logger.debug(
                    f"[ARTIFACT_LOCK] Acquired per-artifact lock for {artifact_id} "
                    f"(lock_id: {lock_info.lock_id})"
                )
                return True
        except Exception as e:
            logger.debug(
                f"[ARTIFACT_LOCK] Failed to acquire per-artifact lock for {artifact_id}: {e}"
            )
            return False
    
    async def release_artifact_lock(self, artifact_id: str):
        """
        Release distributed lock for specific artifact (per-artifact locking).
        
        Note: With USS locking, locks are automatically released when context manager exits.
        This method is kept for backward compatibility but USS handles cleanup automatically.
        """
        lock_key = self._get_artifact_lock_key(artifact_id)
        
        # USS automatically releases locks when context manager exits
        # This method is for backward compatibility only
        logger.debug(
            f"[ARTIFACT_LOCK] Lock release for {artifact_id} "
            f"(handled automatically by USS)"
        )
    
    @asynccontextmanager
    async def locked(
        self,
        project_id: str,
        artifact_type: str,
        retry: bool = True
    ):
        """
        Context manager for artifact locking with automatic release (legacy per-type locking).
        
        Uses USS distributed locking (migrated from manual acquire/release).
        
        Usage:
            async with lock_service.locked(project_id, artifact_type):
                # Critical section - update artifact
                pass
        
        Args:
            project_id: Assignment ID
            artifact_type: Type of artifact
            retry: Whether to retry lock acquisition (USS handles retries internally)
        """
        lock_key = self._get_lock_key(project_id, artifact_type)
        safeguard_service = await get_safeguard_service()
        
        # Use USS distributed locking (automatic retry and release)
        async with safeguard_service.with_lock(
            resource_key=lock_key,
            timeout_seconds=self.lock_timeout,
            owner_id=f"{project_id}:{artifact_type}"
        ) as lock_info:
            logger.debug(
                f"[ARTIFACT_LOCK] Acquired lock for {artifact_type} "
                f"in assignment {project_id} (lock_id: {lock_info.lock_id})"
            )
            yield  # Enter critical section (lock automatically released on exit)
    
    @asynccontextmanager
    async def locked_by_artifact_id(
        self,
        artifact_id: str,
        retry: bool = True
    ):
        """
        Context manager for per-artifact locking with automatic release.
        
        Uses USS distributed locking (migrated from manual acquire/release).
        
        CRITICAL: This enables true multi-widget collaboration by locking individual
        artifacts instead of artifact types. Multiple widgets can edit different
        artifacts concurrently.
        
        Usage:
            async with lock_service.locked_by_artifact_id(artifact_id):
                # Critical section - update artifact
                pass
        
        Args:
            artifact_id: Artifact ID (Convex ID)
            retry: Whether to retry lock acquisition (USS handles retries internally)
        """
        lock_key = self._get_artifact_lock_key(artifact_id)
        safeguard_service = await get_safeguard_service()
        
        # Use USS distributed locking (automatic retry and release)
        async with safeguard_service.with_lock(
            resource_key=lock_key,
            timeout_seconds=self.lock_timeout,
            owner_id=f"artifact:{artifact_id}"
        ) as lock_info:
            logger.debug(
                f"[ARTIFACT_LOCK] Acquired per-artifact lock for {artifact_id} "
                f"(lock_id: {lock_info.lock_id})"
            )
            yield  # Enter critical section (lock automatically released on exit)


# Singleton instance
_lock_service: Optional[ArtifactLockService] = None
_lock_service_lock = threading.Lock()

def get_artifact_lock_service() -> ArtifactLockService:
    """Get singleton lock service instance (thread-safe)."""
    global _lock_service
    if _lock_service is None:
        with _lock_service_lock:
            if _lock_service is None:
                _lock_service = ArtifactLockService()
    return _lock_service

