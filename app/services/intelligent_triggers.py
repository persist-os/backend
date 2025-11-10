"""
Intelligent Trigger Service

Determines when orchestration should run based on intelligent rate limiting.
Prevents orchestrator spam while ensuring timely widget generation.

Rate Limiting Strategy:
- Min 10 messages between orchestrations
- Min 5 minutes between orchestrations (safety valve)
- Only trigger on meaningful changes (high-confidence insights)
"""

import asyncio
import logging
import time
from typing import Optional
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)


class IntelligentTrigger:
    """
    Service for determining when orchestration should run.
    
    Uses Redis-based rate limiting + message count checks to prevent spam
    while ensuring timely orchestrations for meaningful project changes.
    """
    
    def __init__(self):
        self._lock = asyncio.Lock()
    
    async def should_orchestrate(
        self, 
        project_id: str, 
        user_id: str,
        conversation_id: Optional[str] = None
    ) -> bool:
        """
        Determine if orchestration should run for a project.
        
        Uses multiple checks:
        1. Time-based rate limit (min 5 minutes between runs)
        2. Message count (min 10 new messages)
        3. Meaningful change detection (TODO: implement insight check)
        
        Args:
            project_id: The project ID
            user_id: The user ID
            conversation_id: Optional conversation ID for message count
            
        Returns:
            True if orchestration should run, False otherwise
        """
        logger.info(
            f"[IntelligentTrigger] 🎯 EVALUATING orchestration need | "
            f"project: {project_id} | user: {user_id}"
        )
        
        async with self._lock:
            try:
                # Check 1: Time-based rate limit (Redis)
                redis_key = f"orchestration_last:{project_id}"
                
                async def check_redis_limit(client):
                    last_orchestration = await client.get(redis_key)
                    if last_orchestration:
                        # Check if 5 minutes have passed
                        last_time = float(last_orchestration)
                        elapsed = time.time() - last_time
                        if elapsed < 300:  # 5 minutes = 300 seconds
                            remaining = 300 - elapsed
                            logger.info(
                                f"[IntelligentTrigger] ⏭️ TIME LIMIT BLOCKING | "
                                f"project: {project_id} | "
                                f"elapsed: {elapsed:.0f}s / 300s | "
                                f"remaining: {remaining:.0f}s (~{remaining/60:.1f} min)"
                            )
                            return False
                    else:
                        logger.info(
                            f"[IntelligentTrigger] ✅ No time limit (first orchestration) - project: {project_id}"
                        )
                    return True
                
                redis_client = await get_redis_client()
                if redis_client:
                    should_continue = await execute_with_retry(check_redis_limit, client=redis_client)
                    if not should_continue:
                        return False
                else:
                    logger.warning("[IntelligentTrigger] Redis unavailable - allowing orchestration")
                
                # Check 2: Message count (min 10 new messages)
                # Get message count since last orchestration
                logger.info(f"[IntelligentTrigger] 📨 Checking message count...")
                message_count = await self._get_message_count_since_last(
                    project_id, 
                    user_id, 
                    conversation_id
                )
                
                logger.info(
                    f"[IntelligentTrigger] 📊 Message count: {message_count} / 10 required"
                )
                
                if message_count < 10:
                    logger.info(
                        f"[IntelligentTrigger] ⏭️ MESSAGE COUNT BLOCKING | "
                        f"project: {project_id} | "
                        f"messages: {message_count} / 10 required | "
                        f"need {10 - message_count} more messages"
                    )
                    return False
                
                # Check 3: Meaningful change (TODO: implement insight-based check)
                # For MVP, we assume >= 10 messages = meaningful change
                # Future: Check for new high-confidence insights from fingerprint
                
                logger.info(
                    f"[IntelligentTrigger] ✅ Orchestration approved - project: {project_id} | "
                    f"messages: {message_count}"
                )
                return True
                
            except Exception as e:
                logger.error(
                    f"[IntelligentTrigger] Error checking orchestration trigger: {e}",
                    exc_info=True
                )
                # On error, allow orchestration (fail open)
                return True
    
    async def record_orchestration(self, project_id: str) -> None:
        """
        Record that orchestration ran for a project.
        
        Sets Redis key with current timestamp and 1-hour TTL.
        
        Args:
            project_id: The project ID
        """
        try:
            redis_key = f"orchestration_last:{project_id}"
            current_time = time.time()
            
            async def set_redis_record(client):
                # Set with 1 hour TTL (safety valve)
                await client.setex(
                    redis_key,
                    3600,  # 1 hour = 3600 seconds
                    str(current_time)
                )
            
            redis_client = await get_redis_client()
            if redis_client:
                await execute_with_retry(set_redis_record, client=redis_client)
                logger.debug(
                    f"[IntelligentTrigger] 📝 Recorded orchestration - project: {project_id}"
                )
            else:
                logger.warning(
                    f"[IntelligentTrigger] Redis unavailable - could not record orchestration"
                )
        
        except Exception as e:
            logger.error(
                f"[IntelligentTrigger] Error recording orchestration: {e}",
                exc_info=True
            )
            # Silent failure - don't break the orchestration flow
    
    async def _get_message_count_since_last(
        self,
        project_id: str,
        user_id: str,
        conversation_id: Optional[str]
    ) -> int:
        """
        Get message count since last orchestration.
        
        Strategy:
        1. Get last orchestration timestamp from Redis
        2. Query conversation messages created after that timestamp
        3. Return count
        
        Args:
            project_id: The project ID
            user_id: The user ID
            conversation_id: Optional conversation ID
            
        Returns:
            Number of new messages (0 if can't determine)
        """
        try:
            # Get last orchestration time
            redis_key = f"orchestration_last:{project_id}"
            
            async def get_last_time(client):
                last_time = await client.get(redis_key)
                return float(last_time) if last_time else None
            
            redis_client = await get_redis_client()
            last_orchestration_time = None
            
            if redis_client:
                last_orchestration_time = await execute_with_retry(get_last_time, client=redis_client)
            
            # If no last orchestration, return high number to allow first run
            if not last_orchestration_time:
                logger.info(
                    f"[IntelligentTrigger] 📭 No previous orchestration found | "
                    f"project: {project_id} | "
                    f"returning 15 messages (triggers first orchestration)"
                )
                return 15  # Sufficient to trigger first orchestration
            
            # Get conversation to count messages
            if not conversation_id:
                # Try to get conversation from project
                from app.convex_toolkit.api.projects import get_project_by_id
                project = await get_project_by_id(project_id, user_id)
                conversation_id = project.get("conversationId") if project else None
            
            if not conversation_id:
                logger.debug(
                    f"[IntelligentTrigger] No conversation found - project: {project_id}"
                )
                return 0
            
            # Get conversation messages
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            conversation_result = await get_conversation_by_id(user_id, conversation_id)
            
            if not conversation_result.success:
                logger.debug(
                    f"[IntelligentTrigger] Could not fetch conversation - project: {project_id}"
                )
                return 0
            
            conversation = conversation_result.data if isinstance(conversation_result.data, dict) else {}
            messages = conversation.get("messages", [])
            
            # Count messages created after last orchestration
            # Convert last_orchestration_time (unix timestamp in seconds) to milliseconds
            last_time_ms = last_orchestration_time * 1000
            
            new_message_count = sum(
                1 for msg in messages
                if msg.get("timestamp", 0) > last_time_ms
            )
            
            logger.debug(
                f"[IntelligentTrigger] Message count since last - project: {project_id} | "
                f"count: {new_message_count}"
            )
            
            return new_message_count
            
        except Exception as e:
            logger.error(
                f"[IntelligentTrigger] Error getting message count: {e}",
                exc_info=True
            )
            # On error, return 0 to prevent orchestration
            return 0


# Singleton instance
_intelligent_trigger_instance: Optional[IntelligentTrigger] = None
_instance_lock = asyncio.Lock()


async def get_intelligent_trigger() -> IntelligentTrigger:
    """
    Get singleton instance of IntelligentTrigger service.
    
    Returns:
        IntelligentTrigger instance
    """
    global _intelligent_trigger_instance
    
    if _intelligent_trigger_instance is not None:
        return _intelligent_trigger_instance
    
    async with _instance_lock:
        if _intelligent_trigger_instance is None:
            _intelligent_trigger_instance = IntelligentTrigger()
            logger.info("[IntelligentTrigger] ✅ Service initialized")
        
        return _intelligent_trigger_instance

