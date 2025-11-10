"""
Generic, reusable post actions that can be configured for different use cases.

These actions provide common functionality that can be parameterized
through the context to work with different entity types and workflows.
"""

import logging
from typing import Any, Dict, List, Optional

from agno.run.agent import RunOutput
from app.models.agno_run_event_model import AgnoRunEvent
from app.agents.shared.post_actions import PostAction

logger = logging.getLogger(__name__)


class PersistEntityAction(PostAction):
    """
    Generic action to persist any entity type to storage.
    
    Configure via context:
    - entity_type: Type of entity (note, shard, cognitive_field, etc.)
    - entity_extractor: Function name to extract entities from response
    - storage_service: Service to use for storage
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Persist entities based on configuration."""
        try:
            entity_type = context.get("entity_type")
            if not entity_type:
                logger.debug("[PersistEntityAction] No entity_type specified")
                return
            
            user_id = context.get("user_id")
            if not user_id:
                return
            
            # Extract entities from response
            entities = self._extract_entities(run_output, entity_type, context)
            if not entities:
                return
            
            # Determine storage service
            storage_service = context.get("storage_service", "unified_intelligence_service")
            
            # Store entities
            result = await self._store_entities(
                storage_service=storage_service,
                user_id=user_id,
                entity_type=entity_type,
                entities=entities
            )
            
            if result.get("success"):
                # Store IDs in context for downstream actions
                context[f"{entity_type}_ids"] = result.get("entity_ids", [])
                logger.info(f"[PersistEntityAction] Stored {len(entities)} {entity_type} entities")
            else:
                logger.error(f"[PersistEntityAction] Failed to store {entity_type}: {result.get('error')}")
                
        except Exception as e:
            logger.error(f"[PersistEntityAction] Error: {str(e)}", exc_info=True)
    
    def _extract_entities(
        self,
        run_output: RunOutput,
        entity_type: str,
        context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Extract entities from response based on type."""
        response = run_output.content if hasattr(run_output, 'content') else run_output
        
        # Custom extractor function
        extractor = context.get("entity_extractor")
        if extractor and callable(extractor):
            return extractor(response, context)
        
        # Default extraction by entity type
        entities = []
        
        if entity_type == "note" and hasattr(response, 'content'):
            entities.append({
                "content": response.content,
                "userId": context.get("user_id"),
                "title": context.get("title", "Untitled")
            })
        
        elif entity_type == "shard" and hasattr(response, 'shards'):
            for shard in response.shards:
                entity = shard.model_dump() if hasattr(shard, 'model_dump') else dict(shard)
                entity["userId"] = context.get("user_id")
                entities.append(entity)
        
        elif entity_type == "cognitive_field" and hasattr(response, 'cognitive_field'):
            entity = response.cognitive_field.model_dump() if hasattr(response.cognitive_field, 'model_dump') else dict(response.cognitive_field)
            entity["userId"] = context.get("user_id")
            entities.append(entity)
        
        return entities
    
    async def _store_entities(
        self,
        storage_service: str,
        user_id: str,
        entity_type: str,
        entities: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Store entities using the specified service."""
        
        if storage_service == "unified_intelligence_service":
            from app.agents.unified_intelligence.unified_intelligence_system import unified_intelligence_system
            return await unified_intelligence_system.store_entities(
                user_id=user_id,
                entity_type=entity_type,
                entities=entities
            )
        
        elif storage_service == "convex_notes":
            from app.convex_toolkit.api.smart_note_convex import update_note
            note_ids = []
            for entity in entities:
                result = await update_note(
                    note_id=None,
                    updates=entity,
                    user_id=user_id
                )
                if result.get("success"):
                    note_ids.append(result.get("noteId"))
            return {"success": True, "entity_ids": note_ids}
        
        else:
            logger.warning(f"[PersistEntityAction] Unknown storage service: {storage_service}")
            return {"success": False, "error": f"Unknown storage service: {storage_service}"}


class PublishEventAction(PostAction):
    """
    Generic action to publish events/notifications.
    
    Configure via context:
    - event_type: Type of event to publish
    - event_channel: Where to publish (briefing_room, notification_service, etc.)
    - event_data: Data to include in the event
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Publish event based on configuration."""
        try:
            event_type = context.get("event_type")
            event_channel = context.get("event_channel", "briefing_room")
            
            if not event_type:
                return
            
            # Build event data
            event_data = context.get("event_data", {})
            event_data.update({
                "user_id": context.get("user_id"),
                "event_type": event_type,
                "timestamp": context.get("timestamp", 0)
            })
            
            # Publish to appropriate channel
            if event_channel == "briefing_room":
                await self._publish_to_briefing_room(event_type, event_data)
            elif event_channel == "notification_service":
                await self._publish_to_notifications(event_type, event_data)
            else:
                logger.debug(f"[PublishEventAction] Unknown channel: {event_channel}")
                
        except Exception as e:
            logger.error(f"[PublishEventAction] Error: {str(e)}", exc_info=True)
    
    async def _publish_to_briefing_room(self, event_type: str, event_data: Dict[str, Any]) -> None:
        """Publish to briefing room."""
        from app.convex_toolkit.api import briefing_room_convex
        
        if event_type == "widget_completion":
            await briefing_room_convex.publish_widget_completion_briefing(**event_data)
        elif event_type == "stardust_detected":
            await briefing_room_convex.publish_stardust_briefing(**event_data)
        else:
            logger.debug(f"[PublishEventAction] Unsupported briefing type: {event_type}")
    
    async def _publish_to_notifications(self, event_type: str, event_data: Dict[str, Any]) -> None:
        """Publish to notification service."""
        # Placeholder for notification service integration
        logger.info(f"[PublishEventAction] Would notify: {event_type} - {event_data}")


class ConditionalAction(PostAction):
    """
    Execute actions conditionally based on context.
    
    Configure via context:
    - condition: Function that returns bool or string condition name
    - if_true_actions: List of action names to execute if true
    - if_false_actions: List of action names to execute if false
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Execute actions based on condition."""
        try:
            condition = context.get("condition")
            
            # Evaluate condition
            result = False
            if callable(condition):
                result = condition(run_output, context)
            elif isinstance(condition, str):
                result = self._evaluate_named_condition(condition, run_output, context)
            elif isinstance(condition, bool):
                result = condition
            
            # Get actions to execute
            actions_to_run = (
                context.get("if_true_actions", []) if result
                else context.get("if_false_actions", [])
            )
            
            if actions_to_run:
                from app.agents.shared.post_actions import execute_post_actions
                await execute_post_actions(
                    action_names=actions_to_run,
                    run_output=run_output,
                    events=events,
                    context=context
                )
                
        except Exception as e:
            logger.error(f"[ConditionalAction] Error: {str(e)}", exc_info=True)
    
    def _evaluate_named_condition(
        self,
        condition_name: str,
        run_output: RunOutput,
        context: Dict[str, Any]
    ) -> bool:
        """Evaluate named conditions."""
        
        if condition_name == "is_first_message":
            return context.get("is_first_message", False)
        
        elif condition_name == "has_entities":
            response = run_output.content if hasattr(run_output, 'content') else run_output
            return bool(
                hasattr(response, 'shards') or
                hasattr(response, 'cognitive_field') or
                hasattr(response, 'stardust_candidates')
            )
        
        elif condition_name == "message_count_equals_2":
            return context.get("message_count") == 2
        
        else:
            logger.debug(f"[ConditionalAction] Unknown condition: {condition_name}")
            return False


class BatchAction(PostAction):
    """
    Execute multiple actions in parallel or sequence.
    
    Configure via context:
    - batch_actions: List of action configurations
    - batch_mode: "parallel" or "sequential" (default: "parallel")
    """
    
    async def execute(
        self,
        run_output: RunOutput,
        events: List[AgnoRunEvent],
        context: Dict[str, Any]
    ) -> None:
        """Execute batch of actions."""
        try:
            import asyncio
            from app.agents.shared.post_actions import ACTION_REGISTRY
            
            batch_actions = context.get("batch_actions", [])
            batch_mode = context.get("batch_mode", "parallel")
            
            if not batch_actions:
                return
            
            # Create action instances
            tasks = []
            for action_config in batch_actions:
                if isinstance(action_config, str):
                    action_name = action_config
                    action_context = context
                elif isinstance(action_config, dict):
                    action_name = action_config.get("name")
                    # Merge contexts
                    action_context = {**context, **action_config.get("context", {})}
                else:
                    continue
                
                action_class = ACTION_REGISTRY.get(action_name)
                if action_class:
                    action = action_class()
                    if batch_mode == "parallel":
                        tasks.append(action.execute(run_output, events, action_context))
                    else:
                        # Sequential execution
                        await action.execute(run_output, events, action_context)
            
            # Execute parallel tasks if any
            if tasks and batch_mode == "parallel":
                await asyncio.gather(*tasks, return_exceptions=True)
                
        except Exception as e:
            logger.error(f"[BatchAction] Error: {str(e)}", exc_info=True)


# Register generic actions
def register_generic_actions():
    """Register all generic actions with the main registry."""
    from app.agents.shared.post_actions import ACTION_REGISTRY
    
    ACTION_REGISTRY.update({
        "PersistEntity": PersistEntityAction,
        "PublishEvent": PublishEventAction,
        "ConditionalAction": ConditionalAction,
        "BatchAction": BatchAction,
    })


# Auto-register on import
register_generic_actions()
