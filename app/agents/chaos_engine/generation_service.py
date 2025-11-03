"""
Chaos Engine Generation Service

Generates serendipitous insights using humanistic chaos arms.
"""

import logging
from typing import List, Dict, Any
from app.agents.agent_factory import create_agent
from app.agents.agent_config import AgentConfig, AIModelConfig
from .models import ChaosInsight, ChaosGenerationRequest
from .arms import get_random_arm, CHAOS_ARMS
from .redis_storage import chaos_redis_storage

logger = logging.getLogger(__name__)


class ChaosGenerationService:
    """Service for generating chaos insights."""
    
    @staticmethod
    async def generate_chaos_for_user(request: ChaosGenerationRequest) -> List[ChaosInsight]:
        """Generate chaos insights for a user."""
        try:
            logger.info(f"Generating chaos for user {request.user_id}")
            
            insights = []
            
            # Generate insights from random arms
            for _ in range(request.arm_count):
                arm = get_random_arm()
                
                # Create contextual prompt for the agent
                contextual_prompt = f"""
{arm.system_prompt}

Based on this user's context:
- User message: {request.user_message}
- Trigger context: {request.trigger_context}

Generate a serendipitous insight that expands their perspective and challenges conventional thinking using the {arm.arm_name} approach.
"""
                
                # Create agent for chaos generation using existing patterns
                agent = create_agent(
                    user_id=request.user_id,
                    agent_type="chat",
                    additional_context={
                        "chaos_arm": arm.arm_name,
                        "user_message": request.user_message,
                        "trigger_context": request.trigger_context
                    }
                )
                
                # Generate insight using the contextual prompt
                response = agent.run(contextual_prompt)
                
                # Extract content from RunOutput if needed
                content = response
                if hasattr(response, 'content'):
                    content = response.content
                elif hasattr(response, 'output'):
                    content = response.output
                elif not isinstance(response, str):
                    content = str(response)
                
                # Create chaos insight
                insight = ChaosInsight(
                    content=content,
                    arm_id=arm.arm_id,
                    arm_name=arm.arm_name,
                    trigger_context=request.trigger_context,
                    user_context_hash=str(hash(request.user_message))  # Convert to string
                )
                
                insights.append(insight)
                
                logger.debug(f"Generated chaos insight: {arm.arm_name}")
            
            # Store insights in Redis
            for insight in insights:
                await chaos_redis_storage.store_chaos_insight(request.user_id, insight)
            
            logger.info(f"Generated {len(insights)} chaos insights for user {request.user_id}")
            return insights
            
        except Exception as e:
            logger.error(f"Failed to generate chaos for user {request.user_id}: {e}", exc_info=True)
            return []
    
    @staticmethod
    async def generate_chaos_simple(user_id: str, user_message: str, trigger_context: Dict[str, Any]) -> bool:
        """Simple chaos generation for crystal dam overflow trigger."""
        try:
            request = ChaosGenerationRequest(
                user_id=user_id,
                user_message=user_message,
                trigger_context=trigger_context,
                arm_count=3  # Generate 3 insights
            )
            
            insights = await ChaosGenerationService.generate_chaos_for_user(request)
            return len(insights) > 0
            
        except Exception as e:
            logger.error(f"Failed to generate simple chaos: {e}", exc_info=True)
            return False


# Singleton instance
chaos_generation_service = ChaosGenerationService()
