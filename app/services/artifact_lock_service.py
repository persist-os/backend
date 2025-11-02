"""
Artifact Locking Service

Provides distributed locking for artifact updates to prevent race conditions.
Uses Redis for distributed locks and optimistic concurrency via version numbers.
"""
import asyncio
import logging
from typing import Optional
from contextlib import asynccontextmanager
from app.rate_limiter.redis_client import execute_with_retry

logger = logging.getLogger(__name__)


class ArtifactLockService:
    """Manages distributed locks for artifact updates."""
    
    def __init__(self):
        self.lock_timeout = 30  # 30 seconds max lock hold time
        self.retry_delay = 0.1  # 100ms between retries
        self.max_retries = 50  # Max 5 seconds of retries
    
    def _get_lock_key(self, project_id: str, artifact_type: str) -> str:
        """Generate Redis key for artifact lock."""
        return f"artifact:lock:{project_id}:{artifact_type}"
    
    async def acquire_lock(
        self,
        project_id: str,
        artifact_type: str,
        timeout: Optional[int] = None
    ) -> bool:
        """
        Acquire distributed lock for artifact.
        
        Args:
            project_id: Assignment ID
            artifact_type: Type of artifact being locked
            timeout: Lock timeout in seconds (default: 30s)
        
        Returns:
            True if lock acquired, False otherwise
        """
        lock_key = self._get_lock_key(project_id, artifact_type)
        timeout = timeout or self.lock_timeout
        
        # Try to acquire lock with SETNX (set if not exists)
        acquired = await execute_with_retry(
            lambda redis_client: redis_client.set(
                lock_key,
                "locked",
                nx=True,  # Only set if not exists
                ex=timeout  # Expire after timeout
            )
        )
        
        if acquired:
            logger.debug(
                f"[ARTIFACT_LOCK] Acquired lock for {artifact_type} "
                f"in assignment {project_id}"
            )
        
        return bool(acquired)
    
    async def release_lock(self, project_id: str, artifact_type: str):
        """Release distributed lock for artifact."""
        lock_key = self._get_lock_key(project_id, artifact_type)
        
        await execute_with_retry(
            lambda redis_client: redis_client.delete(lock_key)
        )
        
        logger.debug(
            f"[ARTIFACT_LOCK] Released lock for {artifact_type} "
            f"in assignment {project_id}"
        )
    
    @asynccontextmanager
    async def locked(
        self,
        project_id: str,
        artifact_type: str,
        retry: bool = True
    ):
        """
        Context manager for artifact locking with automatic release.
        
        Usage:
            async with lock_service.locked(project_id, artifact_type):
                # Critical section - update artifact
                pass
        
        Args:
            project_id: Assignment ID
            artifact_type: Type of artifact
            retry: Whether to retry lock acquisition
        """
        acquired = False
        retries = 0
        
        # Try to acquire lock with retries
        while not acquired and (not retry or retries < self.max_retries):
            acquired = await self.acquire_lock(project_id, artifact_type)
            
            if not acquired:
                if retry:
                    retries += 1
                    await asyncio.sleep(self.retry_delay)
                else:
                    raise RuntimeError(
                        f"Failed to acquire lock for {artifact_type} "
                        f"in assignment {project_id}"
                    )
        
        if not acquired:
            raise RuntimeError(
                f"Failed to acquire lock for {artifact_type} "
                f"after {retries} retries"
            )
        
        try:
            yield  # Enter critical section
        finally:
            # Always release lock, even if exception occurs
            await self.release_lock(project_id, artifact_type)


# Singleton instance
_lock_service: Optional[ArtifactLockService] = None

def get_artifact_lock_service() -> ArtifactLockService:
    """Get singleton lock service instance."""
    global _lock_service
    if _lock_service is None:
        _lock_service = ArtifactLockService()
    return _lock_service

