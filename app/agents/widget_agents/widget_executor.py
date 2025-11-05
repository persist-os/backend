"""
Widget Executor - Clean, centralized widget execution orchestration.

REFACTORED from artifact_executor_v2.py (939 lines → ~250 lines)
Uses:
- widget_operation_helpers.py for operation logic
- conversational_entity_factory.py for chat posting
- artifact_generator.py for artifact creation

FLOW:
1. Discover artifacts + siblings at runtime
2. Check if widget has enough info (ask questions if not)
3. Plan actions (create/update/skip)
4. Execute actions with proper locking
5. Post artifacts to chat
6. Track effectiveness
"""

import logging
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.widget_agents.widget_operation_helpers import (
    discover_project_artifacts,
    discover_sibling_families,
    check_information_completeness,
    plan_artifact_actions,
    track_prompt_effectiveness,
    extract_family_info
)
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
from app.agents.widget_agents.widget_question import request_user_input
from app.agents.widget_agents.artifact_generator import generate_artifacts_from_plan
from app.convex_toolkit.api.widget_artifacts_convex import save_artifacts_batch

logger = logging.getLogger(__name__)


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
            - status: "completed" or "needs_input"
    """
    try:
        family_name, mission = extract_family_info(widget_config)
        agent_roster = widget_config.get("agentRoster", [])
        
        logger.info(
            f"[WIDGET_EXEC] Executing {family_name} "
            f"with {len(agent_roster)} agents in roster"
        )
        
        # ====================================================================
        # STEP 1: RUNTIME DISCOVERY (dynamic, no pre-defined relationships)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Discovering artifacts and siblings")
        
        # Fetch in parallel for speed
        existing_artifacts, sibling_families = await asyncio.gather(
            discover_project_artifacts(project_id, user_id),
            discover_sibling_families(project_id, user_id, widget_id)
        )
        
        logger.info(
            f"[WIDGET_EXEC] Discovered {len(existing_artifacts)} artifacts, "
            f"{len(sibling_families)} siblings"
        )
        
        # ====================================================================
        # STEP 2: INFORMATION CHECK (does widget have enough info?)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Running information check")
        
        info_check = await check_information_completeness(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            execution_prompt=execution_prompt
        )
        
        # If missing info, ask questions and pause
        if not info_check.has_enough_info:
            logger.info(
                f"[WIDGET_EXEC] Widget needs more information. "
                f"Missing: {info_check.missing_info}"
            )
            
            # Ask the first critical question
            if info_check.questions:
                first_question = info_check.questions[0]
                suggested = None
                if info_check.suggested_answers and len(info_check.suggested_answers) > 0:
                    suggested = info_check.suggested_answers[0]
                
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
        
        # ====================================================================
        # STEP 3: ARTIFACT GENERATION (widget has enough info)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Family has sufficient information, proceeding")
        
        # Plan actions first
        action_plan = await plan_artifact_actions(
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id
        )
        
        if action_plan.collaboration_notes:
            logger.info(f"[WIDGET_EXEC] Collaboration: {action_plan.collaboration_notes}")
        
        # Execute plan (create/update artifacts with proper locking)
        generated_artifacts = await generate_artifacts_from_plan(
            action_plan=action_plan,
            widget_config=widget_config,
            existing_artifacts=existing_artifacts,
            project_id=project_id,
            user_id=user_id,
            execution_prompt=execution_prompt
        )
        
        logger.info(
            f"[WIDGET_EXEC] Successfully generated {len(generated_artifacts)} artifacts"
        )
        
        # ====================================================================
        # STEP 4: POST ARTIFACTS TO CHAT (new - conversational entities)
        # ====================================================================
        
        factory = get_conversational_factory()
        
        for artifact in generated_artifacts:
            artifact_id = artifact.get("artifact_id") or artifact.get("_id")
            artifact_type = artifact.get("artifact_type", "unknown")
            artifact_title = artifact.get("title", "Untitled Artifact")
            
            # Post artifact creation to project conversation
            result = await factory.post_artifact_creation(
                project_id=project_id,
                user_id=user_id,
                artifact_id=artifact_id,
                artifact_type=artifact_type,
                artifact_title=artifact_title,
                widget_id=widget_id,
                family_name=family_name
            )
            
            if result.success:
                logger.info(f"[WIDGET_EXEC] Posted artifact {artifact_id} to conversation")
            else:
                logger.warning(f"[WIDGET_EXEC] Failed to post artifact: {result.error}")
        
        # ====================================================================
        # STEP 5: TRACK EFFECTIVENESS (async, non-blocking)
        # ====================================================================
        
        asyncio.create_task(track_prompt_effectiveness(
            widget_id=widget_id,
            operation="information_check",
            success=True
        ))
        asyncio.create_task(track_prompt_effectiveness(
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
            f"[WIDGET_EXEC] Execution failed for widget {widget_id}: {e}",
            exc_info=True
        )
        
        # Track failure for learning (async, non-blocking)
        asyncio.create_task(track_prompt_effectiveness(
            widget_id=widget_id,
            operation="artifact_generation",
            success=False
        ))
        
        raise

