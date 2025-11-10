"""
Intelligence-specific post actions for the unified pipeline.

These actions handle persistence and processing for intelligence entities
like shards, cognitive fields, and stardust.
"""

import logging
from typing import Any, Dict, List

from agno.run.agent import RunOutput
from app.models.agno_run_event_model import AgnoRunEvent
from app.agents.shared.post_actions import PostAction

logger = logging.getLogger(__name__)


class PersistShardsAction(PostAction):
    """Persist extracted shards to storage."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Persist shards from dual-species extraction."""
        try:
            from app.agents.unified_intelligence.entity_factories import ShardFactory
            
            # Get the structured response - already parsed by Agno
            # When response_model is set, run_output.content is the parsed Pydantic model
            if hasattr(run_output, 'content'):
                response = run_output.content
            else:
                response = run_output
            
            if not hasattr(response, 'shards'):
                return
            
            user_id = context.get("user_id")
            if not user_id:
                return
            
            # Extract context IDs for shard linkage (conversationId, projectId, widgetId)
            # session_id is the conversation_id in context
            conversation_id = context.get("session_id") or context.get("conversation_id")
            project_id = context.get("project_id")
            widget_id = context.get("widget_id")
            
            # Use the bulletproof factory to create shards with context linkage
            if response.shards:
                result = await ShardFactory.create_batch_from_ai_shards(
                    user_id=user_id,
                    ai_shards=response.shards,  # Pass the AI models directly
                    conversation_id=conversation_id,
                    project_id=project_id,
                    widget_id=widget_id
                )
                
                if result.success:
                    context["shard_ids"] = result.created_ids
                    logger.info(f"[PersistShardsAction] Stored {len(result.created_ids)} shards")
                else:
                    logger.error(f"[PersistShardsAction] Failed to store shards: {result.error}")
                    
        except Exception as e:
            logger.error(f"[PersistShardsAction] Error: {str(e)}", exc_info=True)


class PersistStardustAction(PostAction):
    """Persist extracted stardust to storage."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Persist stardust candidates."""
        try:
            from app.agents.unified_intelligence.entity_factories import StardustFactory
            
            # Get the structured response - already parsed by Agno
            # When response_model is set, run_output.content is the parsed Pydantic model
            if hasattr(run_output, 'content'):
                response = run_output.content
            else:
                response = run_output
            
            if not hasattr(response, 'stardust_candidates'):
                return
            
            user_id = context.get("user_id")
            if not user_id:
                return
            
            # Use the bulletproof factory to create stardust
            if response.stardust_candidates:
                result = await StardustFactory.create_batch_from_ai_stardust(
                    user_id=user_id,
                    ai_stardust_list=response.stardust_candidates  # Pass the AI models directly
                )
                
                if result.success:
                    context["stardust_ids"] = result.created_ids
                    logger.info(f"[PersistStardustAction] Stored {len(result.created_ids)} stardust")
                else:
                    logger.error(f"[PersistStardustAction] Failed to store stardust: {result.error}")
                    
        except Exception as e:
            logger.error(f"[PersistStardustAction] Error: {str(e)}", exc_info=True)


class PersistCognitiveFieldAction(PostAction):
    """
    Persist cognitive field to storage.
    
    REQUIREMENTS: Context must include conversationId and projectId.
    Cognitive fields are now per-conversation (1:1 relationship).
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """
        Persist cognitive field (per-conversation).
        
        Required context:
        - user_id: str
        - conversation_id: str (REQUIRED for per-conversation cognitive fields)
        - project_id: str (REQUIRED for project context)
        """
        try:
            from app.agents.unified_intelligence.entity_factories import CognitiveFieldFactory
            
            # Get the structured response - already parsed by Agno
            # When response_model is set, run_output.content is the parsed Pydantic model
            if hasattr(run_output, 'content'):
                response = run_output.content
            else:
                response = run_output
            
            if not hasattr(response, 'cognitive_field'):
                return
            
            user_id = context.get("user_id")
            conversation_id = context.get("conversation_id")
            project_id = context.get("project_id")
            
            if not user_id:
                logger.error("[PersistCognitiveFieldAction] Missing user_id")
                return
            
            if not conversation_id:
                logger.error("[PersistCognitiveFieldAction] Missing conversation_id (REQUIRED for per-conversation cognitive fields)")
                return
            
            if not project_id:
                logger.error("[PersistCognitiveFieldAction] Missing project_id (REQUIRED for project context)")
                return
            
            # Use the bulletproof factory to create cognitive field
            # The factory handles all the snake_case to camelCase conversion
            result = await CognitiveFieldFactory.create_from_ai_field(
                user_id=user_id,
                conversation_id=conversation_id,
                project_id=project_id,
                ai_field=response.cognitive_field  # Pass the AI model directly
            )
            
            if result.success and result.created_ids:
                context["cognitive_field_id"] = result.created_ids[0]
                logger.info(f"[PersistCognitiveFieldAction] Stored cognitive field: {result.created_ids[0]} for conversation {conversation_id}")
            else:
                logger.error(f"[PersistCognitiveFieldAction] Failed: {result.error}")
                
        except Exception as e:
            logger.error(f"[PersistCognitiveFieldAction] Error: {str(e)}", exc_info=True)


class TriggerChaosGenerationAction(PostAction):
    """Trigger chaos generation after cognitive field formation."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Trigger chaos generation."""
        try:
            from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
            
            user_id = context.get("user_id")
            if not user_id:
                return
            
            # Only trigger for cognitive field formation
            if context.get("entity_type") != "cognitive_field":
                return
            
            trigger_context = {
                "user_message": context.get("content", "")[:500],
                "trigger_source": "cognitive_field_formation",
                "entity_type": "cognitive_field",
                "cognitive_field_id": context.get("cognitive_field_id")
            }
            
            success = await chaos_engine_service.trigger_chaos_generation(user_id, trigger_context)
            
            if success:
                logger.info(f"[TriggerChaosGenerationAction] Triggered for user {user_id}")
            else:
                logger.debug(f"[TriggerChaosGenerationAction] Failed for user {user_id}")
                
        except Exception as e:
            logger.error(f"[TriggerChaosGenerationAction] Error: {str(e)}", exc_info=True)


class TrackIntelligenceMetricsAction(PostAction):
    """Track intelligence-specific metrics and analytics."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Track intelligence metrics."""
        try:
            # Calculate metrics
            processing_time = None
            for event in events:
                if event.eventType == "RunCompleted":
                    start_event = next((e for e in events if e.eventType == "RunStarted"), None)
                    if start_event:
                        processing_time = event.createdAt - start_event.createdAt
                    break
            
            # Extract entity counts
            response = run_output.content if hasattr(run_output, 'content') else run_output
            entity_counts = {
                "shards": len(getattr(response, 'shards', [])),
                "stardust": len(getattr(response, 'stardust_candidates', [])),
                "cognitive_fields": 1 if hasattr(response, 'cognitive_field') else 0
            }
            
            # Log metrics
            logger.info(
                f"[IntelligenceMetrics] "
                f"Type: {context.get('entity_type')} | "
                f"User: {context.get('user_id')} | "
                f"Processing: {processing_time}ms | "
                f"Entities: {entity_counts} | "
                f"Provider: {context.get('provider', 'unknown')} | "
                f"Model: {context.get('modelId', 'default')}"
            )
            
            # Could also send to analytics service here
            
        except Exception as e:
            logger.debug(f"[TrackIntelligenceMetricsAction] Error (non-fatal): {str(e)}")


class NotifyProjectOpportunityAction(PostAction):
    """Notify about new project opportunities (stardust)."""
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Send notification about new stardust."""
        try:
            stardust_ids = context.get("stardust_ids", [])
            if not stardust_ids:
                return
            
            # Could send to notification service, briefing room, etc.
            logger.info(
                f"[NotifyProjectOpportunityAction] "
                f"New opportunities detected: {len(stardust_ids)} stardust"
            )
            
            # Example: Publish to briefing room
            from app.convex_toolkit.api import briefing_room_convex
            
            await briefing_room_convex.publish_stardust_briefing(
                user_id=context.get("user_id"),
                stardust_count=len(stardust_ids),
                source=context.get("source_type", "intelligence")
            )
            
        except Exception as e:
            logger.debug(f"[NotifyProjectOpportunityAction] Error (non-fatal): {str(e)}")


# Register intelligence actions with the main registry
def register_intelligence_actions():
    """Register all intelligence-specific actions with the main registry."""
    from app.agents.shared.post_actions import ACTION_REGISTRY
    
    ACTION_REGISTRY.update({
        "PersistShards": PersistShardsAction,
        "PersistStardust": PersistStardustAction,
        "PersistCognitiveField": PersistCognitiveFieldAction,
        "TriggerChaosGeneration": TriggerChaosGenerationAction,
        "TrackIntelligenceMetrics": TrackIntelligenceMetricsAction,
        "NotifyProjectOpportunity": NotifyProjectOpportunityAction,
    })


# Auto-register on import
register_intelligence_actions()
