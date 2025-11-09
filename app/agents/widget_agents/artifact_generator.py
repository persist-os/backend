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
from app.agents.widget_agents.widget_operation_helpers import ArtifactActionPlan, extract_artifact_title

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
                # UPDATE existing artifact with per-artifact locking
                if not action.artifact_id:
                    logger.error(f"[ARTIFACT_GEN] Update action missing artifact_id")
                    continue
                
                logger.info(f"[ARTIFACT_GEN] Acquiring per-artifact lock for {action.artifact_id}")
                
                # PHASE 2: Use per-artifact locking (enables true multi-widget collaboration)
                async with lock_service.locked_by_artifact_id(action.artifact_id):
                    logger.info(f"[ARTIFACT_GEN] Per-artifact lock acquired, updating artifact {action.artifact_id}")
                    
                    # Generate updated artifact data
                    updated_artifact = await generate_single_artifact(
                        widget_config=widget_config,
                        artifact_type=action.artifact_type,
                        user_id=user_id,
                        project_id=project_id,
                        execution_prompt=execution_prompt,
                        existing_artifact_id=action.artifact_id,
                        existing_artifacts=existing_artifacts,
                        conversation_id=conversation_id
                    )
                    
                    if updated_artifact:
                        generated_artifacts.append(updated_artifact)
                        logger.info(f"[ARTIFACT_GEN] Successfully updated {action.artifact_id}")
                    else:
                        logger.error(f"[ARTIFACT_GEN] Failed to update {action.artifact_id}")
                
                # Lock automatically released here
                logger.info(f"[ARTIFACT_GEN] Per-artifact lock released for {action.artifact_id}")
            
            elif action.action == "create":
                # CREATE new artifact (should be rare - artifacts are created upfront)
                # PHASE 2: Artifacts should be created during project creation.
                # Only create if no artifact of this type exists.
                logger.warning(
                    f"[ARTIFACT_GEN] Creating new {action.artifact_type} - "
                    f"this should be rare as artifacts are created upfront during project creation"
                )
                
                new_artifact = await generate_single_artifact(
                    widget_config=widget_config,
                    artifact_type=action.artifact_type,
                    user_id=user_id,
                    project_id=project_id,
                    execution_prompt=execution_prompt,
                    existing_artifact_id=None,
                    existing_artifacts=existing_artifacts,
                    conversation_id=conversation_id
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
        # Extract feedback signals automatically (NO NEW LLM CALLS - uses pattern matching)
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
            extract_feedback=True,  # NEW: Extract feedback signals from artifact generation
            # output_schema removed - use manual parsing instead (see PARSING_FIX_COMPLETE.md)
        )
        
        # Store feedback signals for prompt learning if available
        if hasattr(result, 'feedback_signals') and result.feedback_signals:
            from app.services.unified_feedback_service import get_unified_feedback_service
            unified_feedback_service = get_unified_feedback_service()
            
            # Store general feedback (for any entity tracking)
            artifact_id = artifact_dict.get("_id") or artifact_dict.get("artifact_id")
            if artifact_id:
                await unified_feedback_service.store_general_feedback(
                    entity_type="artifact",
                    entity_id=artifact_id,
                    feedback_signals=result.feedback_signals,
                    user_id=user_id,
                    project_id=project_id,
                    widget_id=widget_id,
                    content_snapshot={
                        "artifactType": artifact_type,
                        "widgetTitle": widget_title,
                        "action": "update" if existing_artifact_id else "create"
                    }
                )
            
            # Store prompt learning feedback (widget-specific for prompt improvement)
            await unified_feedback_service.store_prompt_feedback(
                widget_id=widget_id,
                operation="artifact_generation",
                feedback_signals=result.feedback_signals,
                user_id=user_id
            )
            
            # Update cognitive field preferences (non-blocking, if conversation_id available)
            if conversation_id:
                await unified_feedback_service.update_cognitive_field_preferences(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    feedback_signals=result.feedback_signals
                )
            
            logger.info(
                f"[SINGLE_ARTIFACT] ✅ Stored feedback signals (general + prompt learning + cognitive field) - "
                f"widget={widget_id}, operation=artifact_generation, sentiment={result.feedback_signals.sentiment}"
        )
        
        # Parse output manually (Agno auto-parsing is broken per PARSING_FIX_COMPLETE.md)
        from agno.utils.string import parse_response_model_str
        
        if artifact_model:
            # Extract raw text - EXACT same pattern as intelligence_agent.py:199-267
            raw_output = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
            
            # 🔍 DEBUG: Log raw LLM output to diagnose empty artifacts
            raw_output_preview = str(raw_output)[:500] if isinstance(raw_output, str) else str(raw_output)[:200]
            logger.info(f"[SINGLE_ARTIFACT] 🔍 Raw LLM output preview: {raw_output_preview}...")
            logger.info(f"[SINGLE_ARTIFACT] 🔍 Raw output type: {type(raw_output)}, length: {len(str(raw_output)) if isinstance(raw_output, str) else 'N/A'}")
            
            if isinstance(raw_output, str):
                # Parse manually using Gold Standard pattern
                parsed_artifact = parse_response_model_str(raw_output, artifact_model)
                if parsed_artifact:
                    # Convert to dict for downstream processing
                    if hasattr(parsed_artifact, 'model_dump'):
                        artifact_data = parsed_artifact.model_dump(by_alias=True)
                    elif isinstance(parsed_artifact, dict):
                        artifact_data = parsed_artifact
                    else:
                        artifact_data = artifact_model.model_validate(parsed_artifact).model_dump(by_alias=True)
                    
                    # 🔍 DEBUG: Log parsed artifact structure
                    logger.info(f"[SINGLE_ARTIFACT] ✅ Successfully parsed artifact output manually")
                    logger.info(f"[SINGLE_ARTIFACT] 🔍 Parsed artifact keys: {list(artifact_data.keys()) if isinstance(artifact_data, dict) else 'N/A'}")
                    logger.info(f"[SINGLE_ARTIFACT] 🔍 Parsed artifact['data'] type: {type(artifact_data.get('data'))}, value preview: {str(artifact_data.get('data'))[:200] if artifact_data.get('data') else 'None'}")
                    logger.info(f"[SINGLE_ARTIFACT] 🔍 Parsed artifact['dataModel'] type: {type(artifact_data.get('dataModel'))}, value preview: {str(artifact_data.get('dataModel'))[:200] if artifact_data.get('dataModel') else 'None'}")
                else:
                    logger.warning("[SINGLE_ARTIFACT] ❌ Failed to parse artifact output - will use raw output with lenient validation")
                    logger.warning(f"[SINGLE_ARTIFACT] 🔍 Parse failure - raw_output length: {len(raw_output)}, preview: {raw_output[:300]}")
                    # LENIENT MODE: Wrap raw output instead of failing
                    artifact_data = {"raw_content": raw_output}
            elif isinstance(raw_output, artifact_model):
                # Already parsed (shouldn't happen with manual parsing, but handle gracefully)
                artifact_data = raw_output.model_dump(by_alias=True) if hasattr(raw_output, 'model_dump') else raw_output
                logger.info(f"[SINGLE_ARTIFACT] Output already parsed (unexpected)")
            elif isinstance(raw_output, dict):
                # Already a dict - validate it matches the model
                try:
                    validated = artifact_model.model_validate(raw_output)
                    artifact_data = validated.model_dump(by_alias=True)
                    logger.info(f"[SINGLE_ARTIFACT] Validated dict output")
                except Exception as e:
                    logger.warning(f"[SINGLE_ARTIFACT] Failed to validate dict output: {e} - using as-is with lenient validation")
                    artifact_data = raw_output  # Use as-is, downstream lenient validation will handle it
            else:
                logger.error(f"[SINGLE_ARTIFACT] Unexpected output type: {type(raw_output)}")
                return None
        else:
            # No artifact_model - extract raw content
            artifact_data = result.run_output.content if hasattr(result.run_output, 'content') else {}
            if not artifact_data:
                logger.error("[SINGLE_ARTIFACT] No output_data in result")
                return None
        
        # Post announcement about artifact generation if conversation_id available
        if conversation_id:
            try:
                from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
                family_name = widget_config.get("familyIdentity", {}).get("familyName", "Widget")
                factory = get_conversational_factory()
                
                action_text = "updating" if existing_artifact_id else "creating"
                announcement = f"Generating {artifact_type} artifact ({action_text}). Analyzing context and synthesizing content."
                
                result_announcement = await factory.post_widget_agent_announcement(
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=widget_id,
                    family_name=family_name,
                    agent_name="Artifact Generator",
                    announcement=announcement,
                    conversation_id=conversation_id
                )
                if result_announcement.success:
                    logger.info(f"[SINGLE_ARTIFACT] ✅ Posted announcement to conversation")
            except Exception as e:
                logger.warning(f"[SINGLE_ARTIFACT] Failed to post announcement: {e}")
        
        # ✅ FIX: Extract flat structure from parsed artifact_data
        # artifact_data from LLM parsing (BaseArtifactAIGenerated.model_dump(by_alias=True)) has:
        #   - type: str
        #   - dataModel: Dict[str, Any] (camelCase alias)
        #   - data: Any
        #   - tags: Optional[List[str]]
        # save_artifacts_batch expects flat structure with top-level keys: type, dataModel, data, tags
        # Previous code nested everything under "artifactData", causing dataModel lookup to fail
        
        # Extract fields from parsed artifact (BaseArtifactAIGenerated uses camelCase aliases)
        artifact_type_from_data = artifact_data.get("type") or artifact_type
        
        # Extract title with fallback chain (uses shared utility)
        # Note: artifact_data is the parsed LLM output, not the final artifact dict
        # We need to construct a dict-like structure for the utility function
        artifact_dict_for_title = {
            "title": artifact_data.get("title") if isinstance(artifact_data, dict) else None,
            "data": artifact_data.get("data") if isinstance(artifact_data, dict) else {},
            "type": artifact_type
        }
        artifact_title = extract_artifact_title(
            artifact=artifact_dict_for_title,
            widget_config=widget_config,
            artifact_type=artifact_type
        )
        
        # Handle both successful parsing (flat structure) and fallback cases
        if isinstance(artifact_data, dict) and "data" in artifact_data:
            # Normal case: artifact_data is already flat (from BaseArtifactAIGenerated)
            artifact_data_content = artifact_data.get("data", {})
            artifact_data_model = artifact_data.get("dataModel") or artifact_data.get("data_model", {})
            artifact_tags = artifact_data.get("tags") or []
            
            # 🔍 DEBUG: Log extracted values
            logger.info(f"[SINGLE_ARTIFACT] 🔍 Extracted (normal case): data type={type(artifact_data_content)}, dataModel type={type(artifact_data_model)}")
            
            # Check if data is empty (empty dict, empty list, or None)
            data_is_empty = (
                not artifact_data_content or 
                (isinstance(artifact_data_content, dict) and len(artifact_data_content) == 0) or
                (isinstance(artifact_data_content, list) and len(artifact_data_content) == 0) or
                artifact_data_content is None
            )
            
            # Check if dataModel is empty (empty dict or None)
            dataModel_is_empty = (
                not artifact_data_model or 
                (isinstance(artifact_data_model, dict) and len(artifact_data_model) == 0) or
                artifact_data_model is None
            )
            
            logger.info(f"[SINGLE_ARTIFACT] 🔍 Extracted data empty: {data_is_empty}")
            logger.info(f"[SINGLE_ARTIFACT] 🔍 Extracted dataModel empty: {dataModel_is_empty}")
            
            # ⚠️ WARNING: If both are empty, LLM likely didn't generate proper content
            if data_is_empty and dataModel_is_empty:
                logger.error(f"[SINGLE_ARTIFACT] ❌ CRITICAL: Both data and dataModel are empty! LLM may not have generated content.")
                logger.error(f"[SINGLE_ARTIFACT] ❌ This will result in an empty artifact. Check LLM output and prompts.")
                # Don't fail - allow empty artifact to be saved (better than crashing)
            
        elif isinstance(artifact_data, dict) and "artifactData" in artifact_data:
            # Fallback case: nested structure (shouldn't happen, but handle gracefully)
            logger.warning(f"[SINGLE_ARTIFACT] ⚠️ Using nested structure fallback")
            nested = artifact_data.get("artifactData", {})
            artifact_data_content = nested.get("data", {})
            artifact_data_model = nested.get("dataModel") or nested.get("data_model", {})
            artifact_tags = nested.get("tags") or []
        else:
            # Edge case: malformed data (e.g., {"raw_content": "..."})
            logger.warning(f"[SINGLE_ARTIFACT] ❌ Unexpected artifact_data structure: {type(artifact_data)}")
            logger.warning(f"[SINGLE_ARTIFACT] 🔍 artifact_data value: {artifact_data}")
            artifact_data_content = {}
            artifact_data_model = {}
            artifact_tags = []
        
        # Build artifact dict for Convex with FLAT structure (matches save_artifacts_batch expectations)
        artifact_dict = {
            "projectId": project_id,
            "widgetId": widget_id,
            "userId": user_id,
            "type": artifact_type_from_data,  # Use "type" not "artifactType" (matches save_artifacts_batch)
            "title": artifact_title,  # Include extracted title
            "data": artifact_data_content,  # Top-level, not nested
            "dataModel": artifact_data_model,  # Top-level, not nested - CRITICAL FIX
            "tags": artifact_tags,  # Top-level, not nested
            "metadata": {
                "generatedAt": datetime.now().isoformat(),
                "widgetTitle": widget_title,
                "widgetType": widget_type,
                "action": "update" if existing_artifact_id else "create"
            }
        }
        
        # 🔍 DEBUG: Log final artifact_dict before saving
        logger.info(f"[SINGLE_ARTIFACT] 🔍 Final artifact_dict keys: {list(artifact_dict.keys())}")
        logger.info(f"[SINGLE_ARTIFACT] 🔍 Final artifact_dict['data']: {artifact_dict.get('data')}")
        logger.info(f"[SINGLE_ARTIFACT] 🔍 Final artifact_dict['dataModel']: {artifact_dict.get('dataModel')}")
        logger.info(f"[SINGLE_ARTIFACT] 🔍 Final data is empty: {not artifact_dict.get('data') or (isinstance(artifact_dict.get('data'), dict) and len(artifact_dict.get('data')) == 0)}")
        
        if existing_artifact_id:
            artifact_dict["_id"] = existing_artifact_id
        
        # Save to Convex
        from app.convex_toolkit.api.widget_artifacts_convex import (
            update_artifact_collaboration,
            save_artifacts_batch
        )
        
        if existing_artifact_id:
            # PHASE 3: Use Unified Artifact Service for consistent update handling
            from app.services.unified_artifact_service import get_unified_artifact_service
            
            unified_service = get_unified_artifact_service()
            
            # Update artifact with edit_source tracking, version control, and conflict resolution
            update_result = await unified_service.update_artifact(
                artifact_id=existing_artifact_id,
                data=artifact_data_content,  # Use extracted data content
                tags=artifact_tags,
                updated_by=widget_id,
                edit_source="widget",  # Track that this is a widget edit
                expected_version=None,  # No version check for widget edits (per-artifact lock ensures safety)
                merge_strategy="overwrite"  # Widget edits overwrite (user edits take precedence via user_precedence)
            )
            
            if not update_result.get("success"):
                # Check if it's a version conflict
                if update_result.get("error") == "VERSION_CONFLICT":
                    logger.warning(
                        f"[SINGLE_ARTIFACT] Version conflict detected for {existing_artifact_id}. "
                        f"Artifact may have been updated by another widget or user."
                    )
                    # Conflict info is in update_result["conflict_info"]
                    # For widget edits, we'll log and continue (widgets can retry)
                else:
                    logger.error(
                        f"[SINGLE_ARTIFACT] Update failed for {existing_artifact_id}: {update_result.get('error')}"
                    )
                    return None
            
            # Update artifact_dict with the artifact_id for return value
            artifact_dict["_id"] = existing_artifact_id
            artifact_dict["artifact_id"] = existing_artifact_id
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

