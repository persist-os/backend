"""
Widget Executor - Clean, centralized widget execution orchestration.

REFACTORED from artifact_executor_v2.py (939 lines → ~250 lines)
Uses:
- widget_operation_helpers.py for operation logic
- conversational_entity_factory.py for chat posting
- artifact_generator.py for artifact creation

FLOW:
1. Discover artifacts + siblings at runtime
2. Generate preflight questions proactively (post to chat, no exceptions)
3. Plan actions (create/update/skip)
4. Execute actions with proper locking
5. Post artifacts to chat
6. Track effectiveness
"""

import logging
import asyncio
import time
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.widget_agents.widget_operation_helpers import (
    discover_project_artifacts,
    discover_sibling_families,
    plan_artifact_actions,
    track_prompt_effectiveness,
    extract_family_info,
    extract_artifact_title
)
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
from app.agents.widget_agents.artifact_generator import generate_artifacts_from_plan
from app.services.agent_execution_planner import get_agent_execution_planner
from app.services.agent_coordinator import get_agent_coordinator
from app.convex_toolkit.api.actions_convex import create_action

logger = logging.getLogger(__name__)


async def wait_for_answers(
    conversation_id: str,
    user_id: str,
    question_timestamp: int,
    num_questions: int,
    timeout: int = 60
) -> Dict[str, str]:
    """
    Wait for user to answer preflight questions.
    
    Polls conversation messages for user answers that come after the questions.
    Matches answers to questions by timestamp (answers must be after questions).
    
    Args:
        conversation_id: Conversation ID where questions were posted
        user_id: User ID (for permission check)
        question_timestamp: Timestamp when questions were posted
        num_questions: Number of questions to wait for
        timeout: Maximum time to wait in seconds (default: 60)
    
    Returns:
        Dict mapping question index -> answer text (0-indexed)
        Returns partial answers if timeout occurs
    """
    from app.convex_toolkit.api.chat_convex import get_recent_messages
    
    start_time = time.time()
    answers = {}
    
    logger.info(
        f"[WIDGET_EXEC] ⏳ Waiting for {num_questions} answers "
        f"(timeout: {timeout}s, question_timestamp: {question_timestamp})"
    )
    
    while time.time() - start_time < timeout:
        # Get recent messages from conversation
        messages_result = await get_recent_messages(
            conversation_id=conversation_id,
            limit=50  # Get last 50 messages (should be enough)
        )
        
        if messages_result.success and messages_result.data:
            messages = messages_result.data
            
            # Find user messages (answers) that came after questions
            for msg in messages:
                if msg.get('role') == 'user':
                    msg_timestamp = msg.get('timestamp', 0)
                    # Convert to int if it's a string
                    if isinstance(msg_timestamp, str):
                        try:
                            msg_timestamp = int(msg_timestamp)
                        except (ValueError, TypeError):
                            continue
                    
                    # Answer must come after questions
                    if msg_timestamp > question_timestamp:
                        content = msg.get('content', '').strip()
                        if content:
                            # Use message index as question index (simple matching)
                            # In practice, we match by order: first answer = first question
                            answer_index = len(answers)
                            if answer_index < num_questions:
                                answers[answer_index] = content
                                logger.info(
                                    f"[WIDGET_EXEC] ✅ Received answer {answer_index + 1}/{num_questions}: "
                                    f"{content[:100]}"
                                )
            
            # Check if all questions answered
            if len(answers) >= num_questions:
                logger.info(
                    f"[WIDGET_EXEC] ✅ All {num_questions} questions answered "
                    f"(waited {int(time.time() - start_time)}s)"
                )
                return answers
        
        # Wait before checking again
        await asyncio.sleep(1)
    
    # Timeout - return partial answers
    logger.warning(
        f"[WIDGET_EXEC] ⚠️ Timeout waiting for answers "
        f"(waited {timeout}s, received {len(answers)}/{num_questions} answers)"
    )
    return answers


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    conversation_id: str,  # REQUIRED: Chat always provides conversation_id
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
    # Validate required parameters (defensive programming)
    if not conversation_id:
        raise ValueError(
            f"conversation_id is required for widget execution "
            f"(widget={widget_id}, project={project_id})"
        )
    if not user_id:
        raise ValueError(f"user_id is required for widget execution (widget={widget_id})")
    if not project_id:
        raise ValueError(f"project_id is required for widget execution (widget={widget_id})")
    if not widget_id:
        raise ValueError("widget_id is required for widget execution")
    
    # Generate execution ID for tracking (before try block so it's available in except)
    import time
    execution_id = f"{widget_id}_{int(datetime.now().timestamp())}"
    start_time = time.time()
    
    try:
        family_name, mission = extract_family_info(widget_config)
        agent_roster = widget_config.get("agentRoster", [])
        
        logger.info(
            f"[WIDGET_EXEC] Executing {family_name} "
            f"with {len(agent_roster)} agents in roster (execution_id: {execution_id})"
        )
        
        # Create widget_execution_start action
        start_action_result = await create_action(
            user_id=user_id,
            action_type="widget_execution_start",
            status="in_progress",
            action_data={
                "executionId": execution_id,
                "agentRoster": agent_roster,
            },
            widget_id=widget_id,
            project_id=project_id,
            metadata={
                "executionId": execution_id,
            }
        )
        
        if not start_action_result.success:
            logger.warning(f"[WIDGET_EXEC] Failed to create start action: {start_action_result.error}")
        else:
            logger.info(f"[WIDGET_EXEC] Created widget_execution_start action: {start_action_result.data}")
        
        # ====================================================================
        # STEP 1: RUNTIME DISCOVERY (dynamic, no pre-defined relationships)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Discovering artifacts and siblings")
        
        # Inject conversation_id into widget_config for agent announcements
        widget_config_with_conversation = {**widget_config, "conversation_id": conversation_id}
        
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
        # STEP 2: PREFLIGHT QUESTION GENERATION (only on first user message)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Checking if preflight questions needed (first user message only)")
        
        from app.agents.widget_agents.preflight_question_generator import (
            generate_preflight_questions,
            post_preflight_questions,
            PreflightQuestions  # Import for type checking
        )
        from app.convex_toolkit.api.chat_convex import get_recent_messages
        
        # Check if this is the first user message in the conversation
        # Only generate questions on the FIRST user message, not on subsequent messages
        first_user_message = None
        messages_result = await get_recent_messages(
            conversation_id=conversation_id,
            limit=50  # Get last 50 messages to check for first user message
        )
        
        if messages_result.success and messages_result.data:
            messages = messages_result.data
            # Check if preflight questions have already been posted (avoid duplicates)
            has_preflight_questions = any(
                msg.get('contentType') == 'preflight_questions' 
                for msg in messages
            )
            
            if has_preflight_questions:
                logger.info(
                    f"[WIDGET_EXEC] ⏭️ Preflight questions already posted - skipping generation. "
                    f"Proceeding with execution."
                )
                first_user_message = None  # Skip question generation
            else:
                # Find the first user message (oldest user message)
                user_messages = [msg for msg in messages if msg.get('role') == 'user']
                if user_messages:
                    # Sort by timestamp to get the first one
                    user_messages.sort(key=lambda m: m.get('timestamp', 0))
                    first_user_message = user_messages[0].get('content', '')
                    logger.info(
                        f"[WIDGET_EXEC] ✅ Found first user message: '{first_user_message[:100]}' "
                        f"(total user messages: {len(user_messages)})"
                    )
                else:
                    logger.info("[WIDGET_EXEC] ⚠️ No user messages found in conversation")
                    first_user_message = None
        else:
            logger.warning("[WIDGET_EXEC] ⚠️ Failed to get conversation messages")
            first_user_message = None
        
        # Only generate questions if this is the first user message AND questions haven't been posted
        # If first_user_message is None or empty, skip question generation
        preflight_questions = None
        if first_user_message and first_user_message.strip():
            logger.info(f"[WIDGET_EXEC] ✅ First user message detected - generating preflight questions")
            
            # Generate preflight questions ONLY on first user message
            preflight_questions = await generate_preflight_questions(
                widget_config=widget_config_with_conversation,
                existing_artifacts=existing_artifacts,
                sibling_families=sibling_families,
                project_id=project_id,
                user_id=user_id,
                execution_prompt=execution_prompt,
                first_user_message=first_user_message  # CRITICAL: Pass first_user_message
            )
            
            # Validate questions object structure
            if not preflight_questions:
                logger.error("[WIDGET_EXEC] Preflight question generation returned None")
                raise ValueError("Preflight question generation failed completely")
            
            if not isinstance(preflight_questions, PreflightQuestions):
                logger.error(f"[WIDGET_EXEC] Invalid preflight questions type: {type(preflight_questions)}")
                raise ValueError(f"Invalid preflight questions object: {type(preflight_questions)}")
            
            if not hasattr(preflight_questions, 'questions'):
                logger.error("[WIDGET_EXEC] Preflight questions missing 'questions' attribute")
                raise ValueError("Preflight questions object missing required 'questions' attribute")
            
            # Only post questions if they exist (non-empty list)
            if preflight_questions.questions:
                logger.info(
                    f"[WIDGET_EXEC] ✅ Generated {len(preflight_questions.questions)} preflight questions. "
                    f"Posting to conversation and waiting for answers."
                )
                
                # Post questions to conversation
                question_timestamp = int(time.time() * 1000)  # Current timestamp in ms
                await post_preflight_questions(
                    project_id=project_id,
                    user_id=user_id,
                    widget_id=widget_id,
                    family_name=family_name,
                    questions=preflight_questions,
                    conversation_id=conversation_id
                )
                
                # CRITICAL: Wait for user answers BEFORE proceeding
                num_questions = len(preflight_questions.questions)
                logger.info(
                    f"[WIDGET_EXEC] ⏳ Waiting for {num_questions} answers before proceeding..."
                )
                user_answers = await wait_for_answers(
                    conversation_id=conversation_id,
                    user_id=user_id,
                    question_timestamp=question_timestamp,
                    num_questions=num_questions,
                    timeout=60
                )
                
                if user_answers:
                    logger.info(
                        f"[WIDGET_EXEC] ✅ Received {len(user_answers)}/{num_questions} answers: {user_answers}"
                    )
                else:
                    logger.warning(
                        f"[WIDGET_EXEC] ⚠️ No answers received after timeout, proceeding with available context"
                    )
            else:
                logger.info(
                    f"[WIDGET_EXEC] ✅ No preflight questions needed - context is sufficient. "
                    f"Proceeding with execution."
                )
        else:
            logger.info(
                f"[WIDGET_EXEC] ⏭️ Not the first user message - skipping preflight questions. "
                f"Proceeding with execution."
            )
        
        # ====================================================================
        # STEP 3: ARTIFACT GENERATION (widget has enough info)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Family has sufficient information, proceeding")
        
        # Check if widget has multi-agent roster
        agent_roster = widget_config.get("agentRoster", [])
        
        if agent_roster and len(agent_roster) > 1:
            # ================================================================
            # MULTI-AGENT EXECUTION PATH
            # ================================================================
            logger.info(
                f"[WIDGET_EXEC] Multi-agent execution: {len(agent_roster)} agents in roster"
            )
            
            # Step 1: Plan multi-agent execution
            planner = get_agent_execution_planner()
            execution_plan = await planner.plan_execution(
                widget_config=widget_config,
                existing_artifacts=existing_artifacts,
                project_id=project_id,
                user_id=user_id
            )
            
            logger.info(
                f"[WIDGET_EXEC] Execution plan: {execution_plan.total_agents} agents, "
                f"{execution_plan.core_agents} core, {execution_plan.specialist_agents} specialists"
            )
            
            # Step 2: Execute multi-agent plan (agents coordinate with dependencies)
            coordinator = get_agent_coordinator()
            coordination_result = await coordinator.execute_plan(
                plan=execution_plan,
                widget_config=widget_config,
                existing_artifacts=existing_artifacts,
                sibling_families=sibling_families,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,  # REQUIRED: Chat always provides conversation_id
                execution_prompt=execution_prompt
            )
            
            if not coordination_result.get("success"):
                logger.error(
                    f"[WIDGET_EXEC] Multi-agent coordination failed: "
                    f"{coordination_result.get('error')}"
                )
                raise Exception(f"Multi-agent execution failed: {coordination_result.get('error')}")
            
            # Phase 4: Coordinator handles artifact persistence internally
            # Extract artifact IDs from coordination result (artifacts already saved)
            artifact_ids = coordination_result.get("artifact_ids", [])
            
            logger.info(
                f"[WIDGET_EXEC] Multi-agent execution complete: "
                f"{coordination_result.get('agents_executed')} agents, "
                f"{len(artifact_ids)} artifacts created, "
                f"{coordination_result.get('execution_time_seconds'):.2f}s"
            )
            
            # Build generated_artifacts list from artifact IDs for return structure
            # (Artifacts already saved and posted to chat by coordinator)
            generated_artifacts = [
                {"artifact_id": aid, "_id": aid} for aid in artifact_ids
            ]
            
        else:
            # ================================================================
            # SINGLE-AGENT EXECUTION PATH (legacy, backward compatible)
            # ================================================================
            logger.info(
                f"[WIDGET_EXEC] Single-agent execution "
                f"(no roster or single agent)"
            )
            
            # Plan actions first
            action_plan = await plan_artifact_actions(
                widget_config=widget_config_with_conversation,
                existing_artifacts=existing_artifacts,
                sibling_families=sibling_families,
                project_id=project_id,
                user_id=user_id
            )
            
            if action_plan.collaboration_notes:
                logger.info(f"[WIDGET_EXEC] Collaboration: {action_plan.collaboration_notes}")
            
            # Execute plan (create/update artifacts with proper locking)
            # Pass user answers to artifact generation
            execution_context = {
                'user_answers': user_answers,
                'execution_prompt': execution_prompt
            }
            generated_artifacts = await generate_artifacts_from_plan(
                action_plan=action_plan,
                widget_config=widget_config_with_conversation,
                existing_artifacts=existing_artifacts,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,
                execution_prompt=execution_prompt,
                user_answers=user_answers  # Pass answers to artifact generation
            )
        
        logger.info(
            f"[WIDGET_EXEC] Successfully generated {len(generated_artifacts)} artifacts"
        )
        
        # Create artifact_update actions for each artifact (links widget-artifact relationship)
        artifact_ids = []
        for artifact in generated_artifacts:
            artifact_id = artifact.get("artifact_id") or artifact.get("_id")
            if artifact_id:
                artifact_ids.append(artifact_id)
                
                # Create artifact_update action
                artifact_action_result = await create_action(
                    user_id=user_id,
                    action_type="artifact_update",
                    status="completed",
                    action_data={
                        "executionId": execution_id,
                        "updateType": "create",  # Artifacts are created, not updated
                    },
                    widget_id=widget_id,
                    artifact_id=artifact_id,
                    project_id=project_id,
                    metadata={
                        "executionId": execution_id,
                    }
                )
                
                if not artifact_action_result.success:
                    logger.warning(f"[WIDGET_EXEC] Failed to create artifact_update action for {artifact_id}: {artifact_action_result.error}")
                else:
                    logger.debug(f"[WIDGET_EXEC] Created artifact_update action for {artifact_id}")
        
        # ====================================================================
        # STEP 4: POST ARTIFACTS TO CHAT
        # ====================================================================
        # Phase 4: For multi-agent path, artifacts already posted by coordinator
        # For single-agent path, post artifacts here
        if agent_roster and len(agent_roster) > 1:
            # Multi-agent: Artifacts already posted by coordinator
            logger.info(
                f"[WIDGET_EXEC] Artifacts already posted to chat by coordinator "
                f"({len(generated_artifacts)} artifacts)"
            )
        else:
            # Single-agent: Post artifacts to chat
            factory = get_conversational_factory()
            
            for artifact in generated_artifacts:
                artifact_id = artifact.get("artifact_id") or artifact.get("_id")
                artifact_type = artifact.get("artifact_type", "unknown")
                
                # Extract title with fallback chain (uses shared utility)
                artifact_title = extract_artifact_title(
                    artifact=artifact,
                    widget_config=widget_config,
                    artifact_type=artifact_type
                )
                
                # Post artifact creation to project conversation
                result = await factory.post_artifact_creation(
                    project_id=project_id,
                    user_id=user_id,
                    artifact_id=artifact_id,
                    artifact_type=artifact_type,
                    artifact_title=artifact_title,
                    widget_id=widget_id,
                    family_name=family_name,
                    conversation_id=conversation_id  # Pass conversation_id from chat
                )
                
                if result.success:
                    logger.info(f"[WIDGET_EXEC] Posted artifact {artifact_id} to conversation")
                else:
                    logger.warning(f"[WIDGET_EXEC] Failed to post artifact: {result.error}")
        
        # ====================================================================
        # STEP 5: TRACK EFFECTIVENESS (blocking, lightweight)
        # ====================================================================
        
        await track_prompt_effectiveness(
            widget_id=widget_id,
            operation="information_check",
            success=True
        )
        await track_prompt_effectiveness(
            widget_id=widget_id,
            operation="artifact_generation",
            success=len(generated_artifacts) > 0
        )
        
        # Create widget_execution_complete action
        duration_ms = int((time.time() - start_time) * 1000)
        complete_action_result = await create_action(
            user_id=user_id,
            action_type="widget_execution_complete",
            status="completed",
            action_data={
                "executionId": execution_id,
                "artifactCount": len(generated_artifacts),
                "artifactIds": artifact_ids,
            },
            widget_id=widget_id,
            project_id=project_id,
            metadata={
                "executionId": execution_id,
                "durationMs": duration_ms,
            }
        )
        
        if not complete_action_result.success:
            logger.warning(f"[WIDGET_EXEC] Failed to create complete action: {complete_action_result.error}")
        else:
            logger.info(f"[WIDGET_EXEC] Created widget_execution_complete action: {complete_action_result.data}")
        
        return {
            "output_id": execution_id,  # Use consistent execution_id
            "artifacts": generated_artifacts,
            "project_id": project_id,
            "widget_id": widget_id,
            "status": "completed"
        }
        
    except ValueError as e:
        # Validation errors - don't track as failures
        logger.error(
            f"[WIDGET_EXEC] Validation error for widget {widget_id}: {e}",
            exc_info=True
        )
        raise
    except Exception as e:
        # Unexpected errors - track and re-raise
        # Extract family_name safely (may not be defined if error occurs early)
        try:
            family_name, _ = extract_family_info(widget_config)
        except Exception:
            family_name = "Unknown Family"
        
        logger.error(
            f"[WIDGET_EXEC] Execution failed for widget {widget_id} "
            f"(project={project_id}, user={user_id}, family={family_name}, execution_id={execution_id}): {e}",
            exc_info=True,
            extra={
                "widget_id": widget_id,
                "project_id": project_id,
                "user_id": user_id,
                "family_name": family_name,
                "execution_prompt_length": len(execution_prompt) if execution_prompt else 0,
                "execution_id": execution_id
            }
        )
        
        # Create widget_execution_failed action
        duration_ms = int((time.time() - start_time) * 1000)
        failed_action_result = await create_action(
            user_id=user_id,
            action_type="widget_execution_failed",
            status="failed",
            action_data={
                "executionId": execution_id,
                "error": str(e),
            },
            widget_id=widget_id,
            project_id=project_id,
            metadata={
                "executionId": execution_id,
                "durationMs": duration_ms,
            }
        )
        
        if not failed_action_result.success:
            logger.warning(f"[WIDGET_EXEC] Failed to create failed action: {failed_action_result.error}")
        
        # Blocking tracking (not fire-and-forget)
        await track_prompt_effectiveness(
            widget_id=widget_id,
            operation="artifact_generation",
            success=False
        )
        
        raise

