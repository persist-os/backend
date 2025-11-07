"""
Artifact-Aware Widget Executor v2

CRITICAL PHILOSOPHY:
- Widgets are autonomous AI agents
- Artifacts are structured data outputs
- Widgets DECIDE what artifacts to create/update
- Widgets SEE all project artifacts
- Widgets ASK questions if they lack information
- Widgets NEVER hallucinate or fill in blanks

Flow:
1. Fetch existing artifacts (widget becomes artifact-aware)
2. Pre-check: Does widget have enough info?
3. If NO: Ask user questions, pause execution
4. If YES: Generate artifacts
5. Save artifacts to Convex
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile
from app.models.artifact_registry import ArtifactRegistry
from app.convex_toolkit.api.widget_artifacts_convex import (
    get_project_artifacts,
    save_artifacts_batch
)
from app.agents.widget_agents.widget_question import request_user_input
from app.services.artifact_lock_service import get_artifact_lock_service
from pydantic import BaseModel, Field
from typing import Literal

logger = logging.getLogger(__name__)


class ArtifactAction(BaseModel):
    """Widget's plan for a single artifact action."""
    action: Literal["create", "update", "skip"] = Field(
        description="What action to take: create new artifact, update existing, or skip"
    )
    artifact_type: str = Field(
        description="Type of artifact (e.g., 'structured_list', 'tracker', 'timeline')"
    )
    artifact_id: Optional[str] = Field(
        None,
        description="ID of existing artifact to update (required if action='update')"
    )
    reason: str = Field(
        description="Why this action was chosen (brief explanation)"
    )


class ArtifactActionPlan(BaseModel):
    """Widget's complete action plan for all artifacts."""
    actions: List[ArtifactAction] = Field(
        description="List of actions widget plans to take"
    )
    collaboration_notes: Optional[str] = Field(
        None,
        description="Notes about collaboration with sibling families"
    )


class ArtifactDecision(BaseModel):
    """Widget's decision about what artifacts to create/update."""
    action: Literal["create", "update", "skip"] = Field(
        description="What to do: create new artifact, update existing, or skip"
    )
    artifact_type: Optional[Literal["structured_list", "report", "analysis", "summary", "tracker", "timeline"]] = Field(
        None,
        description="Type of artifact to create/update"
    )
    artifact_id: Optional[str] = Field(
        None,
        description="ID of existing artifact to update (if action=update)"
    )
    reasoning: str = Field(
        description="Why this action was chosen"
    )


class InformationCheck(BaseModel):
    """Widget's assessment of whether it has enough information."""
    has_enough_info: bool = Field(
        description="True if widget has all information needed to complete task"
    )
    missing_info: List[str] = Field(
        default_factory=list,
        description="List of specific information that is missing"
    )
    questions: List[str] = Field(
        default_factory=list,
        description="Specific questions to ask user (if has_enough_info=False)"
    )
    suggested_answers: Optional[List[List[str]]] = Field(
        None,
        description="Suggested answers for each question (parallel array)"
    )


async def _ensure_prompts_exist(
    widget_config: Dict[str, Any],
    operation: str,
    user_id: str
) -> bool:
    """
    Ensure prompts exist for widget operation. Generate if missing.
    
    Non-blocking lazy prompt generation - logs errors but doesn't fail execution.
    
    Args:
        widget_config: Widget configuration with familyIdentity and agentRoster
        operation: Operation type (e.g., "information_check", "artifact_generation")
        user_id: User ID
    
    Returns:
        True if prompts exist or were generated, False if generation failed
    """
    try:
        from app.convex_toolkit.api.prompts_convex import query_widget_prompts
        from app.services.widget_prompt_generator import get_widget_prompt_generator
        
        widget_id = widget_config.get("_id") or widget_config.get("widget_id")
        
        # Check if prompts exist
        prompts_response = await query_widget_prompts(
            widget_id=widget_id,
            operation=operation
        )
        
        if prompts_response.success and prompts_response.data:
            logger.info(f"[PROMPTS] Found {len(prompts_response.data)} prompts for {operation}")
            return True
        
        # No prompts - generate them
        logger.warning(f"[PROMPTS] No prompts found for {operation}, generating...")
        generator = get_widget_prompt_generator()
        prompt_id = await generator.generate_widget_prompt(
            widget_config=widget_config,
            operation=operation,
            user_id=user_id
        )
        
        if prompt_id:
            logger.info(f"[PROMPTS] ✅ Generated prompt: {prompt_id}")
            return True
        else:
            logger.error(f"[PROMPTS] ❌ Failed to generate prompt")
            return False
            
    except Exception as e:
        logger.error(f"[PROMPTS] Error ensuring prompts: {e}", exc_info=True)
        return False


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    execution_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Execute widget family with full family awareness and runtime discovery.
    
    Widget discovers artifacts and siblings at RUNTIME via background jobs.
    No pre-defined relationships - everything is dynamic.
    
    Args:
        widget_id: Widget ID
        widget_config: Full widget configuration (including familyIdentity, agentRoster, etc.)
        user_id: User ID
        project_id: Project ID
        execution_prompt: Optional custom execution context
    
    Returns:
        Dict with:
            - output_id: Execution ID
            - artifacts: List of generated artifact dicts
            - project_id: Project ID
            - widget_id: Widget ID
    """
    try:
        # Extract family identity (NEW - Phase 2)
        family_identity = widget_config.get("familyIdentity", {})
        agent_roster = widget_config.get("agentRoster", [])
        
        family_name = family_identity.get("familyName", "Unknown Family")
        logger.info(
            f"[ARTIFACT_EXECUTOR_V2] Executing {family_name} "
            f"with {len(agent_roster)} agents in roster"
        )
        
        # STEP 1: Fetch ALL artifacts in project (widget discovers at runtime)
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Discovering artifacts for project {project_id}")
        existing_artifacts_response = await get_project_artifacts(
            project_id=project_id,
            user_id=user_id
        )
        
        existing_artifacts = []
        if existing_artifacts_response.success and existing_artifacts_response.data:
            existing_artifacts = existing_artifacts_response.data
            logger.info(
                f"[ARTIFACT_EXECUTOR_V2] Discovered {len(existing_artifacts)} artifacts"
            )
        
        # STEP 2: Fetch ALL widget families in project (widget discovers siblings)
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Discovering sibling families")
        from app.convex_toolkit.api.project_widgets_convex import get_project_widgets_by_project
        
        all_families_response = await get_project_widgets_by_project(
            project_id=project_id,
            user_id=user_id
        )
        
        sibling_families = []
        if all_families_response and hasattr(all_families_response, 'data'):
            all_families = all_families_response.data or []
            # Filter out self
            sibling_families = [
                w for w in all_families
                if w.get("_id") != widget_id and w.get("widget_id") != widget_id
            ]
            logger.info(
                f"[ARTIFACT_EXECUTOR_V2] Discovered {len(sibling_families)} sibling families"
            )
        
        # STEP 3: Fetch project conversation for message vector search
        # WHY: Widgets need access to conversation messages for context enrichment.
        # This enables vector search over messages, allowing widgets to understand
        # project history and user intent. Per Phase 1B of widget_superpowers_activation blueprint.
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Fetching project conversation")
        from app.convex_toolkit.api.chat_convex import get_or_create_project_conversation
        
        conversation_response = await get_or_create_project_conversation(
            project_id=project_id,
            user_id=user_id
        )
        project_conversation_id = conversation_response.get("conversationId") if conversation_response.get("success") else None
        
        if project_conversation_id:
            logger.info(f"[ARTIFACT_EXECUTOR_V2] Using conversation {project_conversation_id} for context")
        else:
            logger.warning(f"[ARTIFACT_EXECUTOR_V2] No conversation found, vector search will skip messages")
        
        # STEP 3.5: Ensure prompts exist (lazy generation)
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Ensuring prompts exist")
        await _ensure_prompts_exist(
            widget_config=widget_config,
            operation="information_check",
            user_id=user_id
        )
        await _ensure_prompts_exist(
            widget_config=widget_config,
            operation="artifact_generation",
            user_id=user_id
        )
        
        # STEP 4: Post A2A planning announcement (Pattern B: A2A Posting)
        # WHY: Pre-execution coordination enables widget families to collaborate.
        # Other widgets can see what this widget plans to do and coordinate accordingly.
        # Per Phase 3 of widget_superpowers_activation blueprint. Non-blocking per LAW IV.
        try:
            from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
            
            await store_a2a_note(
                agent_id=widget_id,
                conversation_id=project_conversation_id,
                project_id=project_id,
                report={
                    "announcement": f"{family_name} starting artifact generation",
                    "existing_artifacts": len(existing_artifacts),
                    "sibling_families": len(sibling_families),
                    "status": "planning"
                },
                user_id=user_id
            )
            logger.info(f"[A2A] ✅ Posted planning announcement for {family_name}")
        except Exception as e:
            logger.warning(f"[A2A] Failed to post planning announcement: {e}")
            # Don't fail execution on A2A error - per LAW IV, non-critical operations wrapped in try/except
        
        # STEP 5: Pre-check - Does widget have enough information?
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Running information check")
        info_check = await _check_information_completeness(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            execution_prompt=execution_prompt,
            conversation_id=project_conversation_id
        )
        
        # STEP 6: If missing info, ask questions and pause
        if not info_check.has_enough_info:
            logger.info(
                f"[ARTIFACT_EXECUTOR_V2] Widget needs more information. "
                f"Missing: {info_check.missing_info}"
            )
            
            # Ask the first critical question
            if info_check.questions:
                first_question = info_check.questions[0]
                suggested = None
                if info_check.suggested_answers and len(info_check.suggested_answers) > 0:
                    suggested = info_check.suggested_answers[0]
                
                # Get family name for conversation posting
                family_identity = widget_config.get("familyIdentity", {})
                family_name = family_identity.get("familyName", widget_config.get("title", "Widget"))
                
                # This will raise NeedsUserInputException and pause execution
                request_user_input(
                    question=first_question,
                    context={
                        "user_id": user_id,
                        "widget_id": widget_id,
                        "project_id": project_id,
                        "family_name": family_name,  # For conversation posting
                        "missing_info": info_check.missing_info,
                        "all_questions": info_check.questions
                    },
                    suggested_answers=suggested
                )
                # Execution stops here - will resume when user answers
        
        # STEP 7: Widget has enough info - proceed with artifact generation
        logger.info(f"[ARTIFACT_EXECUTOR_V2] Family has sufficient information, proceeding")
        
        # Generate artifacts with full family awareness
        generated_artifacts = await _generate_artifacts(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            widget_id=widget_id,
            execution_prompt=execution_prompt,
            conversation_id=project_conversation_id
        )
        
        logger.info(
            f"[ARTIFACT_EXECUTOR_V2] Successfully generated {len(generated_artifacts)} artifacts"
        )
        
        # Post A2A completion announcement (Pattern B: A2A Posting)
        # WHY: Post-execution communication enables widget families to see what was created.
        # Other widgets can discover new artifacts and coordinate future work accordingly.
        # Per Phase 2 of widget_superpowers_activation blueprint. Non-blocking per LAW IV.
        try:
            from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
            
            family_identity = widget_config.get("familyIdentity", {})
            family_name = family_identity.get("familyName", widget_config.get("title", "Widget"))
            
            await store_a2a_note(
                agent_id=widget_id,
                conversation_id=project_conversation_id,
                project_id=project_id,
                report={
                    "announcement": f"{family_name} completed artifact generation",
                    "artifacts_created": [
                        {"type": a.get("artifactType"), "id": a.get("_id")}
                        for a in generated_artifacts
                    ],
                    "status": "completed"
                },
                user_id=user_id
            )
            logger.info(f"[A2A] ✅ Posted completion announcement for {family_name}")
        except Exception as e:
            logger.warning(f"[A2A] Failed to post completion announcement: {e}")
            # Don't fail execution on A2A error - per LAW IV, non-critical operations wrapped in try/except
        
        # Track prompt effectiveness (async, non-blocking)
        # Track multiple operations that were used
        import asyncio
        asyncio.create_task(_track_prompt_effectiveness(
            widget_id=widget_id,
            operation="information_check",
            success=True
        ))
        asyncio.create_task(_track_prompt_effectiveness(
            widget_id=widget_id,
            operation="artifact_generation",
            success=len(generated_artifacts) > 0
        ))
        
        return {
            "output_id": f"{widget_id}_{int(datetime.now().timestamp())}",
            "artifacts": generated_artifacts,
            "project_id": project_id,
            "widget_id": widget_id,
            "status": "completed"
        }
        
    except Exception as e:
        logger.error(
            f"[ARTIFACT_EXECUTOR_V2] Execution failed for widget {widget_id}: {e}",
            exc_info=True
        )
        
        # Track failure for learning (async, non-blocking)
        import asyncio
        asyncio.create_task(_track_prompt_effectiveness(
            widget_id=widget_id,
            operation="artifact_generation",
            success=False
        ))
        
        raise


async def _check_information_completeness(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    execution_prompt: Optional[str],
    conversation_id: Optional[str] = None
) -> InformationCheck:
    """
    Pre-check: Ask widget family if it has enough information to complete its task.
    
    Uses Universal Prompt System for dynamic, learning-enabled prompts.
    
    Returns:
        InformationCheck with assessment and potential questions
    """
    try:
        from app.services.prompt_formatters import PromptFormatters
        
        # Execute check using unified run_agent() API with Universal Prompt System
        # Now uses Convex-stored widget prompts with lazy generation
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="information_check",
            provider="azure",  # Azure Llama 4 Scout for fast structured output
            model_id="llama-4-scout-17b-16e",
            project_id=project_id,
            widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
            widget_config=widget_config,  # Contains familyIdentity, agentRoster
            operation="information_check",  # Operation-specific prompts from Convex
            template_context={  # Template variables for {{variable}} substitution
                "artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts),
                "siblings": PromptFormatters.format_siblings(sibling_families),
                "execution_context": PromptFormatters.format_execution_context(execution_prompt)
            },
            # Context enrichment with conversation messages enabled
            # WHY: Widgets need full platform awareness - user info, shards, project items,
            # A2A notes, and conversation messages. Per Phase 1B of widget_superpowers_activation blueprint.
            # Pattern: Context Enrichment (Pattern A from blueprint) - copied from chat_agent.py
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=True,
                include_project_items=True,
                include_a2a_notes=True,
                manual_overrides={
                    "project_id": project_id,
                    "conversation_id": conversation_id,  # Enables vector search over messages
                    "content_types": ["message", "note", "shard"],
                    "vector_search_limit": 10
                }
            ),
            output_schema=InformationCheck  # Pydantic-native structured output
        )
        
        # Extract structured output from result
        info_check = result.output_data
        
        if not info_check:
            logger.error("[INFO_CHECK] No output_data in result")
            # Default to safe: assume we need more info
            return InformationCheck(
                has_enough_info=False,
                missing_info=["Unable to verify information completeness"],
                questions=["Please provide more context about what you want this widget to do."]
            )
        
        logger.info(
            f"[INFO_CHECK] Result: has_enough_info={info_check.has_enough_info}, "
            f"questions={len(info_check.questions)}"
        )
        
        return info_check
        
    except Exception as e:
        logger.error(f"[INFO_CHECK] Error: {e}", exc_info=True)
        # Default to safe: assume we need more info
        return InformationCheck(
            has_enough_info=False,
            missing_info=["Error during information check"],
            questions=["Please provide more context about your project."]
        )


async def _plan_artifact_actions(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str
) -> ArtifactActionPlan:
    """
    Widget decides what artifacts to create/update/skip.
    
    Uses Universal Prompt System with dynamic block composition.
    
    Returns:
        ArtifactActionPlan with list of actions to take
    """
    try:
        from app.services.prompt_formatters import PromptFormatters
        
        # Execute planning using Universal Prompt System with Convex prompts
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type="artifact_planner",
            provider="azure",  # Azure Llama 4 Scout
            model_id="llama-4-scout-17b-16e",
            project_id=project_id,
            widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
            widget_config=widget_config,
            operation="artifact_planning",
            template_context={
                "artifacts": PromptFormatters.format_artifacts_detail(existing_artifacts),
                "siblings": PromptFormatters.format_siblings(sibling_families)
            },
            output_schema=ArtifactActionPlan
        )
        
        # Extract structured output
        action_plan = result.output_data
        
        if not action_plan:
            logger.error("[ARTIFACT_PLAN] No output_data in result")
            # Default: create one artifact of widget's default type
            default_type = _get_artifact_type_for_widget(widget_config.get("widget_type", "unknown"))
            return ArtifactActionPlan(
                actions=[
                    ArtifactAction(
                        action="create",
                        artifact_type=default_type,
                        reason="Planning failed, defaulting to create"
                    )
                ]
            )
        
        logger.info(
            f"[ARTIFACT_PLAN] Planned {len(action_plan.actions)} actions"
        )
        
        return action_plan
        
    except Exception as e:
        logger.error(f"[ARTIFACT_PLAN] Error: {e}", exc_info=True)
        # Default: create one artifact
        default_type = _get_artifact_type_for_widget(widget_config.get("widget_type", "unknown"))
        return ArtifactActionPlan(
            actions=[
                ArtifactAction(
                    action="create",
                    artifact_type=default_type,
                    reason="Error during planning, defaulting to create"
                )
            ]
        )


async def _generate_artifacts(
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    sibling_families: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    widget_id: str,
    execution_prompt: Optional[str],
    conversation_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Generate artifacts using widget family AI with full family awareness and runtime discovery.
    
    NOW INCLUDES DECISION-MAKING: Widget first decides what to do (create/update/skip),
    then executes the plan with proper locking for updates.
    
    Returns:
        List of artifact dicts ready for Convex storage
    """
    try:
        # STEP 1: Widget decides what to do (NEW - Connection 1)
        logger.info("[ARTIFACT_GEN] Step 1: Planning actions")
        action_plan = await _plan_artifact_actions(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id
        )
        
        if action_plan.collaboration_notes:
            logger.info(f"[ARTIFACT_GEN] Collaboration notes: {action_plan.collaboration_notes}")
        
        # STEP 2: Execute each action in the plan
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
                # UPDATE existing artifact with locking (NEW - Connection 1)
                if not action.artifact_id:
                    logger.error(f"[ARTIFACT_GEN] Update action missing artifact_id")
                    continue
                
                logger.info(f"[ARTIFACT_GEN] Acquiring lock for {action.artifact_type}")
                
                # Acquire lock before updating
                async with lock_service.locked(project_id, action.artifact_type):
                    logger.info(f"[ARTIFACT_GEN] Lock acquired, updating artifact {action.artifact_id}")
                    
                    # Generate updated artifact data
                    updated_artifact = await _generate_single_artifact(
                        widget_config=widget_config,
                        artifact_type=action.artifact_type,
                        user_id=user_id,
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
                logger.info(f"[ARTIFACT_GEN] Lock released for {action.artifact_type}")
            
            elif action.action == "create":
                # CREATE new artifact (existing logic)
                logger.info(f"[ARTIFACT_GEN] Creating new {action.artifact_type}")
                
                new_artifact = await _generate_single_artifact(
                    widget_config=widget_config,
                    artifact_type=action.artifact_type,
                    user_id=user_id,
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


async def _generate_single_artifact(
    widget_config: Dict[str, Any],
    artifact_type: str,
    user_id: str,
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
        execution_prompt: Optional execution context
        existing_artifact_id: If updating, ID of existing artifact
        existing_artifacts: All existing artifacts (for context)
    
    Returns:
        Artifact dict ready for Convex storage, or None on failure
    """
    try:
        from app.services.prompt_formatters import PromptFormatters
        
        # Extract widget info
        widget_id = widget_config.get("_id", "")
        widget_title = widget_config.get("title", "Unknown Widget")
        widget_type = widget_config.get("widget_type", "unknown")
        project_id = widget_config.get("projectId", "")
        
        # Get Pydantic model for this artifact type
        artifact_model = ArtifactRegistry.get_model(artifact_type)
        if not artifact_model:
            logger.error(f"[SINGLE_ARTIFACT] No model found for type: {artifact_type}")
            return None
        
        # Execute generation using Universal Prompt System with Convex prompts
        result = await run_agent(
            user_id=user_id,
            input="",  # Prompt composed from Convex blocks
            agent_type=f"artifact_generator_{widget_type}",
            provider="azure",  # Azure Llama 4 Scout
            model_id="llama-4-scout-17b-16e",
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
            "projectId": widget_config.get("projectId", ""),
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
                project_id=widget_config.get("projectId", "")
            )
            
            if not save_response.success:
                logger.error(f"[SINGLE_ARTIFACT] Create failed: {save_response.error}")
                return None
        
        return artifact_dict
        
    except Exception as e:
        logger.error(f"[SINGLE_ARTIFACT] Error: {e}", exc_info=True)
        return None


def _format_family_identity(family_identity: Dict[str, Any], agent_roster: List[Dict[str, Any]]) -> str:
    """Format family identity and agent roster for context."""
    if not family_identity:
        # Fallback for widgets without family identity (backward compatibility)
        return "WIDGET IDENTITY:\n- Legacy widget (no family identity)"
    
    lines = ["FAMILY IDENTITY:"]
    lines.append(f"- Family Name: {family_identity.get('familyName', 'Unknown')}")
    lines.append(f"- Mission: {family_identity.get('mission', 'No mission defined')}")
    lines.append(f"- Collaboration Style: {family_identity.get('collaborationStyle', 'No style defined')}")
    lines.append(f"- Quality Standard: {family_identity.get('qualityStandard', 'No standard defined')}")
    
    if agent_roster:
        lines.append("\nAGENT ROSTER (You can spawn these agents as needed):")
        for agent in agent_roster:
            lines.append(f"\n  {agent.get('roleName', 'Unknown Role')}:")
            lines.append(f"  - Personality: {agent.get('personality', 'N/A')}")
            lines.append(f"  - Responsibilities: {', '.join(agent.get('responsibilities', []))}")
            lines.append(f"  - Spawn Condition: {agent.get('spawnCondition', 'N/A')}")
    else:
        lines.append("\nAGENT ROSTER: No agents defined")
    
    return "\n".join(lines)


def _format_siblings(sibling_families: List[Dict[str, Any]]) -> str:
    """Format sibling family information for context."""
    if not sibling_families:
        return "No sibling families in this project. You are the only family."
    
    lines = []
    for sibling in sibling_families:
        family_identity = sibling.get("familyIdentity", {})
        title = sibling.get("title", "Unknown Widget")
        family_name = family_identity.get("familyName", title)
        mission = family_identity.get("mission", "No mission")
        
        lines.append(f"- {family_name}: {mission}")
    
    return "\n".join(lines)


def _format_artifacts_summary(artifacts: List[Dict[str, Any]]) -> str:
    """Format artifacts as brief summary for information check."""
    if not artifacts:
        return "No existing artifacts in this project."
    
    summary_lines = []
    for artifact in artifacts:
        artifact_type = artifact.get("artifactType", "unknown")
        widget_id = artifact.get("widgetId", "unknown")
        created = artifact.get("createdAt", 0)
        
        summary_lines.append(f"- {artifact_type} (created by widget {widget_id})")
    
    return "\n".join(summary_lines)


def _format_artifacts_detail(artifacts: List[Dict[str, Any]]) -> str:
    """Format artifacts with full detail for generation context."""
    if not artifacts:
        return "No existing artifacts. You are starting fresh."
    
    detail_lines = []
    for idx, artifact in enumerate(artifacts, 1):
        artifact_type = artifact.get("artifactType", "unknown")
        artifact_data = artifact.get("artifactData", {})
        artifact_id = artifact.get("_id", "unknown")
        
        detail_lines.append(f"\n{idx}. {artifact_type.upper()} (ID: {artifact_id})")
        detail_lines.append(f"   Data: {str(artifact_data)[:200]}...")  # Truncate for readability
    
    return "\n".join(detail_lines)


def _get_artifact_type_for_widget(widget_type: str) -> str:
    """
    Map widget_type to default artifact_type.
    
    This provides a sensible default, but widget AI can decide differently.
    """
    mapping = {
        "tracker": "tracker",
        "task_tracker": "structured_list",
        "decision_logger": "tracker",
        "analyzer": "analysis",
        "reporter": "report",
        "summarizer": "summary",
        "timeline": "timeline"
    }
    
    return mapping.get(widget_type, "structured_list")  # Default fallback


def _find_matching_artifact(
    artifact_type: str,
    existing_artifacts: List[Dict[str, Any]]
) -> Optional[str]:
    """
    Find existing artifact of same type to update.
    
    Returns artifact ID if found, None if should create new.
    """
    for artifact in existing_artifacts:
        if artifact.get("artifactType") == artifact_type:
            return artifact.get("_id")
    
    return None


# ============================================================================
# NEW: ARTIFACT EDITING (Task 2)
# ============================================================================

async def update_artifact_from_widget(
    widget_id: str,
    project_id: str,
    user_id: str,
    artifact_id: str,
    updates: Dict[str, Any],
    reason: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update an existing artifact from a widget.
    
    Widgets call this when they want to EDIT existing artifacts
    instead of creating new ones.
    
    Args:
        widget_id: Widget making the update
        project_id: Project ID
        user_id: User ID
        artifact_id: Artifact to update
        updates: Fields to update (partial update)
        reason: Why the update is needed (for logging)
    
    Returns:
        Dict with success status and updated artifact
    """
    from app.convex_toolkit.api.artifacts_convex import update_artifact as convex_update_artifact
    from app.convex_toolkit.api.chat_convex import add_message_to_conversation, get_or_create_project_conversation
    from app.convex_toolkit.api.project_widgets_convex import get_widget
    
    try:
        logger.info(f"[UPDATE_ARTIFACT] Widget {widget_id} updating artifact {artifact_id}")
        if reason:
            logger.info(f"[UPDATE_ARTIFACT] Reason: {reason}")
        
        # 1. Update artifact in Convex
        # Extract data from updates if present
        artifact_data = updates.get("data") or updates.get("artifactData")
        artifact_tags = updates.get("tags")
        
        result = await convex_update_artifact(
            artifact_id=artifact_id,
            data=artifact_data,
            tags=artifact_tags,
            updated_by=widget_id
        )
        
        if not result.success:
            logger.error(f"[UPDATE_ARTIFACT] Failed: {result.error}")
            return {"success": False, "error": result.error}
        
        # 2. Get widget info for message
        widget_response = await get_widget(widget_id, user_id)
        widget = widget_response.data if widget_response.success else {}
        widget_title = widget.get("title", "Widget")
        
        # 3. Post update message to project thread
        conversation_response = await get_or_create_project_conversation(
            project_id=project_id,
            user_id=user_id
        )
        
        if conversation_response.get("success"):
            conversation_id = conversation_response.get("conversationId")
            
            # Format update message
            update_keys = list(updates.keys())
            update_summary = f"Updated {len(update_keys)} field(s): {', '.join(update_keys)}"
            
            message = f"🔄 **{widget_title}** updated artifact\n\n{update_summary}"
            if reason:
                message += f"\n\n*Reason: {reason}*"
            
            await add_message_to_conversation(
                conversation_id=conversation_id,
                user_id=user_id,
                message={
                    "text": message,
                    "role": "assistant",
                    "type": "text",
                    "contentType": "artifact_update",
                    "metadata": {
                        "artifactId": artifact_id,
                        "widgetId": widget_id
                    }
                }
            )
        
        logger.info(f"[UPDATE_ARTIFACT] Successfully updated artifact {artifact_id}")
        return {"success": True, "artifact_id": artifact_id}
        
    except Exception as e:
        logger.error(f"[UPDATE_ARTIFACT] Exception: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


async def _track_prompt_effectiveness(
    widget_id: str,
    operation: str,
    success: bool,
    execution_time_ms: Optional[int] = None
) -> None:
    """
    Track prompt effectiveness after widget execution.
    
    Updates Convex prompt metrics:
    - Effectiveness score (0.0 to 1.0)
    - Success rate
    - Usage count
    
    Args:
        widget_id: Widget ID
        operation: Operation type (e.g., "information_check", "artifact_generation")
        success: Whether execution was successful
        execution_time_ms: Optional execution time in milliseconds
    """
    try:
        from app.convex_toolkit.api.prompts_convex import (
            query_widget_prompts,
            update_prompt_effectiveness,
            increment_prompt_usage
        )
        
        # Query prompts used for this widget + operation
        prompts_response = await query_widget_prompts(
            widget_id=widget_id,
            operation=operation
        )
        
        if not prompts_response.success or not prompts_response.data:
            logger.debug(f"[EFFECTIVENESS] No prompts found for {widget_id} - {operation}")
            return
        
        prompts = prompts_response.data
        
        # Calculate effectiveness score
        # Success: 1.0, Failure: 0.3 (some value in trying)
        effectiveness = 1.0 if success else 0.3
        
        # Adjust for execution time (faster is better)
        if execution_time_ms and success:
            # Optimal range: 1000-5000ms
            if execution_time_ms < 1000:
                effectiveness = min(1.0, effectiveness + 0.1)  # Bonus for speed
            elif execution_time_ms > 10000:
                effectiveness = max(0.5, effectiveness - 0.2)  # Penalty for slowness
        
        # Update each prompt used
        for prompt in prompts:
            prompt_id = prompt.get("_id")
            if not prompt_id:
                continue
            
            # Get current metrics
            current_effectiveness = prompt.get("effectiveness", 1.0)
            current_success_rate = prompt.get("successRate", 1.0)
            current_usage = prompt.get("usageCount", 0)
            
            # Calculate new metrics (exponential moving average)
            alpha = 0.2  # Weight for new data
            new_effectiveness = (alpha * effectiveness) + ((1 - alpha) * current_effectiveness)
            new_success_rate = (alpha * (1.0 if success else 0.0)) + ((1 - alpha) * current_success_rate)
            
            # Update in Convex
            await update_prompt_effectiveness(
                prompt_id=prompt_id,
                effectiveness=new_effectiveness,
                success_rate=new_success_rate,
                usage_increment=1
            )
            
            logger.info(
                f"[EFFECTIVENESS] Updated prompt {prompt_id}: "
                f"effectiveness={new_effectiveness:.2f}, success_rate={new_success_rate:.2f}, "
                f"usage={current_usage + 1}"
            )
        
    except Exception as e:
        # Don't fail execution if tracking fails
        logger.warning(f"[EFFECTIVENESS] Tracking failed: {e}", exc_info=True)

