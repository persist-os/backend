"""
Chaos Engine Service

Main service for chaos engine functionality.
"""

import logging
from typing import Optional, Dict, Any
from .models import ChaosInsight
from .redis_storage import chaos_redis_storage
from .generation_service import chaos_generation_service

logger = logging.getLogger(__name__)


class ChaosEngineService:
    """Main chaos engine service."""
    
    @staticmethod
    async def get_chaos_for_agent(user_id: str) -> Optional[str]:
        """Get chaos insight for agent context injection."""
        try:
            # Get random chaos insight
            insight = await chaos_redis_storage.get_random_chaos_insight(user_id)
            
            if insight:
                # Format for agent context
                chaos_context = f"""
=== SERENDIPITOUS INSIGHT ===
{insight.content}

Source: {insight.arm_name}
"""
                logger.debug(f"Injected chaos insight for user {user_id}: {insight.arm_name}")
                return chaos_context
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get chaos for agent: {e}", exc_info=True)
            return None
    
    @staticmethod
    async def trigger_chaos_generation(user_id: str, trigger_context: Dict[str, Any]) -> bool:
        """Trigger chaos generation (for crystal dam overflow)."""
        try:
            logger.info(f"Triggering chaos generation for user {user_id}")
            
            # Use trigger context to create user message
            user_message = trigger_context.get("user_message", "crystal dam overflow")
            
            # Generate chaos
            success = await chaos_generation_service.generate_chaos_simple(
                user_id=user_id,
                user_message=user_message,
                trigger_context=trigger_context
            )
            
            if success:
                logger.info(f"Successfully generated chaos for user {user_id}")
            else:
                logger.warning(f"Failed to generate chaos for user {user_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to trigger chaos generation: {e}", exc_info=True)
            return False
    
    @staticmethod
    async def get_chaos_status(user_id: str) -> Dict[str, Any]:
        """Get chaos status for a user."""
        try:
            available_count = await chaos_redis_storage.get_available_chaos_count(user_id)
            
            return {
                "user_id": user_id,
                "available_insights": available_count,
                "has_chaos": available_count > 0
            }
            
        except Exception as e:
            logger.error(f"Failed to get chaos status: {e}", exc_info=True)
            return {
                "user_id": user_id,
                "available_insights": 0,
                "has_chaos": False
            }


# Singleton instance
chaos_engine_service = ChaosEngineService()
