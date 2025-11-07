"""
Artifact Generator - Handles artifact creation and updates from action plans.

Extracted from artifact_executor_v2.py for cleaner architecture.
Uses Universal Prompt System with Convex prompts.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile
from app.models.artifact_registry import ArtifactRegistry
from app.services.artifact_lock_service import get_artifact_lock_service
from app.agents.widget_agents.widget_operation_helpers import ArtifactActionPlan

logger = logging.getLogger(__name__)


async def generate_artifacts_from_plan(
    action_plan: ArtifactActionPlan,
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    conversation_id: str,  # REQUIRED: Chat always provides conversation_id
    execution_prompt: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Execute artifact action plan (create/update/skip).
    
    Uses proper locking for updates to prevent race conditions.
    
    Args:
        action_plan: Plan from widget (what to create/update/skip)
        widget_config: Widget configuration
        existing_artifacts: All existing artifacts (for context)
        project_id: Project ID
        user_id: User ID
        execution_prompt: Optional execution context
    
    Returns:
        List of generated artifact dicts ready for Convex storage
    """
    try:
        generated_artifacts = []
        lock_service = get_artifact_lock_service()
        
        for action in action_plan.actions:
            logger.info(
                f"[ARTIFACT_GEN] Executing action: {action.action} "
                f"for {action.artifact_type} - {action.reason}"
            )
            
            if action.action == "skip":
                # No work needed
                logger.info(f"[ARTIFACT_GEN] Skipping {action.artifact_type}")
                continue
            
            elif action.action == "update":
                # UPDATE existing artifact with locking
                if not action.artifact_id:
                    logger.error(f"[ARTIFACT_GEN] Update action missing artifact_id")
                    continue
                
                logger.info(f"[ARTIFACT_GEN] Acquiring lock for {action.artifact_type}")
                
                # Acquire lock before updating
                async with lock_service.locked(project_id, action.artifact_type):
                    logger.info(f"[ARTIFACT_GEN] Lock acquired, updating artifact {action.artifact_id}")
                    
                    # Generate updated artifact data
                    updated_artifact = await generate_single_artifact(
                        widget_config=widget_config,
                        artifact_type=action.artifact_type,
                        user_id=user_id,
                        project_id=project_id,
                        execution_prompt=execution_prompt,
                        existing_artifact_id=action.artifact_id,
                        existing_artifacts=existing_artifacts
                    )
                    
                    if updated_artifact:
                        generated_artifacts.append(updated_artifact)
                        logger.info(f"[ARTIFACT_GEN] Successfully updated {action.artifact_id}")
                    else:
                        logger.error(f"[ARTIFACT_GEN] Failed to update {action.artifact_id}")
                
                # Lock automatically released here
                logger.info(f"[ARTIFACT_GEN] Lock released for {action.artifact_type}")
            
            elif action.action == "create":
                # CREATE new artifact
                logger.info(f"[ARTIFACT_GEN] Creating new {action.artifact_type}")
                
                new_artifact = await generate_single_artifact(
                    widget_config=widget_config,
                    artifact_type=action.artifact_type,
                    user_id=user_id,
                    project_id=project_id,
                    execution_prompt=execution_prompt,
                    existing_artifact_id=None,
                    existing_artifacts=existing_artifacts
                )
                
                if new_artifact:
                    generated_artifacts.append(new_artifact)
                    logger.info(f"[ARTIFACT_GEN] Successfully created {action.artifact_type}")
                else:
                    logger.error(f"[ARTIFACT_GEN] Failed to create {action.artifact_type}")
        
        logger.info(f"[ARTIFACT_GEN] Completed {len(generated_artifacts)} artifact operations")
        return generated_artifacts
        
    except Exception as e:
        logger.error(f"[ARTIFACT_GEN] Error: {e}", exc_info=True)
        return []


async def generate_single_artifact(
    widget_config: Dict[str, Any],
    artifact_type: str,
    user_id: str,
    project_id: str,
    execution_prompt: Optional[str],
    existing_artifact_id: Optional[str],
    existing_artifacts: List[Dict[str, Any]],
    conversation_id: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Generate or update a single artifact using Universal Prompt System.
    
    Args:
        widget_config: Widget configuration
        artifact_type: Type of artifact to generate
        user_id: User ID
        project_id: Project ID
        execution_prompt: Optional execution context
        existing_artifact_id: If updating, ID of existing artifact
        existing_artifacts: All existing artifacts (for context)
    
    Returns:
        Artifact dict ready for Convex storage, or None on failure
    """
    try:
        from app.services.prompt_formatters import PromptFormatters
        
        # Extract widget info
        widget_id = widget_config.get("_id") or widget_config.get("widget_id", "")
        widget_title = widget_config.get("title", "Unknown Widget")
        widget_type = widget_config.get("widget_type", "unknown")
        
        # Get Pydantic model for this artifact type
        # CRITICAL: Use get_ai_model() for output_schema - LLM generates BaseArtifactAIGenerated, not BaseArtifact
        artifact_model = ArtifactRegistry.get_ai_model(artifact_type)
        if not artifact_model:
            logger.error(f"[SINGLE_ARTIFACT] No model found for type: {artifact_type}")
            return None
        
        # Execute generation using Universal Prompt System with Convex prompts
        # CRITICAL: Use Google Gemini for artifact generation - much better at structured JSON output
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type=f"artifact_generator_{widget_type}",
            provider="google",  # Changed from azure - Gemini is better at structured output
            model_id="gemini-2.0-flash-exp",  # Changed from llama - better JSON generation
            project_id=project_id,
            widget_config=widget_config,
            widget_id=widget_id,
            operation="artifact_generation",
            template_context={
                "artifact_type": artifact_type,
                "execution_context": PromptFormatters.format_execution_context(execution_prompt),
                "action": "update" if existing_artifact_id else "create",
                "existing_artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts)
            },
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_project_items=True,
                include_a2a_notes=True,
                manual_overrides={
                    "project_id": project_id,
                    "conversation_id": conversation_id,
                    "content_types": ["message", "note", "shard"],
                    "vector_search_limit": 10
                }
            ),
            output_schema=artifact_model
        )
        
        # Extract generated artifact
        artifact_data = result.output_data
        
        if not artifact_data:
            logger.error("[SINGLE_ARTIFACT] No output_data in result")
            return None
        
        # Build artifact dict for Convex
        artifact_dict = {
            "projectId": project_id,
            "widgetId": widget_id,
            "userId": user_id,
            "artifactType": artifact_type,
            "artifactData": artifact_data.model_dump(by_alias=True),
            "metadata": {
                "generatedAt": datetime.now().isoformat(),
                "widgetTitle": widget_title,
                "widgetType": widget_type,
                "action": "update" if existing_artifact_id else "create"
            }
        }
        
        if existing_artifact_id:
            artifact_dict["_id"] = existing_artifact_id
        
        # Save to Convex
        from app.convex_toolkit.api.widget_artifacts_convex import (
            update_artifact_collaboration,
            save_artifacts_batch
        )
        
        if existing_artifact_id:
            # Use collaboration update
            success = await update_artifact_collaboration(
                artifact_id=existing_artifact_id,
                widget_id=widget_id,
                artifact_data=artifact_data.model_dump(by_alias=True),
                user_id=user_id
            )
            
            if not success:
                logger.error(f"[SINGLE_ARTIFACT] Update failed for {existing_artifact_id}")
                return None
        else:
            # Create new artifact
            save_response = await save_artifacts_batch(
                artifacts=[artifact_dict],
                user_id=user_id,
                project_id=project_id
            )
            
            if not save_response.success:
                logger.error(f"[SINGLE_ARTIFACT] Create failed: {save_response.error}")
                return None
            
            # Extract artifact ID from response
            if save_response.data and len(save_response.data) > 0:
                artifact_dict["_id"] = save_response.data[0].get("artifact_id")
                artifact_dict["artifact_id"] = artifact_dict["_id"]
        
        return artifact_dict
        
    except Exception as e:
        logger.error(f"[SINGLE_ARTIFACT] Error: {e}", exc_info=True)
        return None

