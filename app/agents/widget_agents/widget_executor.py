"""
Widget Executor - Clean, centralized widget execution orchestration.

REFACTORED from artifact_executor_v2.py (939 lines → ~250 lines)
Uses:
- widget_operation_helpers.py for operation logic
- conversational_entity_factory.py for chat posting
- artifact_generator.py for artifact creation

FLOW:
1. Discover artifacts + siblings at runtime
2. Plan actions (create/update/skip)
3. Execute actions with proper locking
4. Post artifacts to chat
5. Track effectiveness
"""

import logging
import asyncio
import time
from typing import Dict, Any, Optional, List
from datetime import datetime

from app.agents.widget_agents.widget_operation_helpers import (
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
from app.services.widget_context_coordinator import get_widget_context_coordinator
from app.convex_toolkit.api.actions_convex import create_action

logger = logging.getLogger(__name__)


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
        
        logger.info(f"[WIDGET_EXEC] Discovering siblings (artifacts handled by coordinator)")
        
        # Inject conversation_id into widget_config for agent announcements
        widget_config_with_conversation = {**widget_config, "conversation_id": conversation_id}
        
        # Fetch siblings only (artifacts will be fetched by coordinator)
        sibling_families = await discover_sibling_families(project_id, user_id, widget_id)
        
        # Get coordinator instance and initialize context (empty list, coordinator will fetch)
        coordinator = get_widget_context_coordinator()
        await coordinator.initialize_context(
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id,
            initial_artifacts=[]  # Empty list, coordinator will fetch via refresh_artifacts()
        )
        
        # Refresh artifacts to populate coordinator state
        await coordinator.refresh_artifacts(
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id
        )
        
        logger.info(
            f"[WIDGET_EXEC] Discovered {len(sibling_families)} siblings "
            f"(artifacts managed by coordinator)"
        )
        
        # ====================================================================
        # STEP 2: FETCH TOOL EXECUTION RESULTS FROM A2A NOTES (Phase 4)
        # ====================================================================
        
        # Read tool execution A2A notes for artifact generation
        tool_execution_results = {}
        try:
            from app.convex_toolkit.api.a2a_notes_convex import get_latest_a2a_notes
            
            a2a_notes_result = await get_latest_a2a_notes(
                conversation_id=conversation_id,
                project_id=project_id,
                limit=10
            )
            
            if a2a_notes_result.success and a2a_notes_result.data:
                notes = a2a_notes_result.data.get("notes", []) if isinstance(a2a_notes_result.data, dict) else []
                
                # Filter for tool_executor A2A notes
                tool_execution_notes = [
                    note for note in notes
                    if isinstance(note, dict) and note.get("agentId") == "tool_executor"
                ]
                
                if tool_execution_notes:
                    logger.info(
                        f"[WIDGET_EXEC] Found {len(tool_execution_notes)} tool execution A2A note(s)"
                    )
                    
                    # Extract tool results from A2A notes
                    for note in tool_execution_notes:
                        report = note.get("report", {})
                        if isinstance(report, dict):
                            tool_calls = report.get("toolCalls", [])
                            tool_name = report.get("tool_name", "unknown")
                            
                            if tool_calls:
                                tool_execution_results[tool_name] = {
                                    "tool_calls": tool_calls,
                                    "results": {
                                        tc.get("name", "unknown"): tc.get("result")
                                        for tc in tool_calls
                                        if isinstance(tc, dict) and tc.get("result") is not None
                                    },
                                    "summary": f"Executed {len(tool_calls)} tool call(s)"
                                }
                                logger.info(
                                    f"[WIDGET_EXEC] Extracted tool results for {tool_name}: "
                                    f"{len(tool_calls)} tool call(s)"
                                )
                else:
                    logger.debug(f"[WIDGET_EXEC] No tool_executor A2A notes found")
            else:
                logger.debug(f"[WIDGET_EXEC] Failed to fetch A2A notes: {a2a_notes_result.error}")
        except Exception as e:
            logger.warning(
                f"[WIDGET_EXEC] Failed to fetch tool execution results from A2A notes: {e}. "
                f"Continuing without tool data."
            )
        
        # ====================================================================
        # STEP 3: ARTIFACT GENERATION (widget has enough info)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Family has sufficient information, proceeding")
        
        # Check if widget has multi-agent roster
        agent_roster = widget_config.get("agentRoster", [])
        
        # Build dynamic prompt for tool executor if it exists in agentRoster
        has_tool_executor = any(
            a.get("agentId") == "tool_executor" or a.get("agent_id") == "tool_executor"
            for a in agent_roster
        )
        
        if has_tool_executor:
            try:
                # Use Pattern 6 (toolkit) to get conversation
                from app.convex_toolkit.api.chat_convex import get_conversation_by_id
                
                conversation_response = await get_conversation_by_id(user_id, conversation_id)
                conversation = conversation_response.data if conversation_response.success else None
                
                if conversation:
                    # Extract conversation context
                    messages = conversation.get("messages", []) if isinstance(conversation, dict) else []
                    user_messages = [
                        m.get("content", "") 
                        for m in messages 
                        if isinstance(m, dict) and m.get("role") == "user" and m.get("content")
                    ]
                    
                    if user_messages:
                        latest_user_message = user_messages[-1]
                        recent_messages = user_messages[-3:] if len(user_messages) >= 3 else user_messages
                        
                        # Build dynamic prompt
                        dynamic_prompt = f"""Execute tools to gather information for: {latest_user_message}

Context from conversation:
{chr(10).join(f"- {msg}" for msg in recent_messages)}

Your task: Execute tools and post results to A2A notes."""
                        
                        # Store in widget_config
                        widget_config["tool_executor_prompt"] = dynamic_prompt
                        logger.info(
                            f"[WIDGET_EXEC] Built dynamic prompt for tool executor "
                            f"(length: {len(dynamic_prompt)} chars)"
                        )
                    else:
                        logger.debug(f"[WIDGET_EXEC] No user messages found in conversation for tool executor prompt")
                else:
                    logger.debug(f"[WIDGET_EXEC] Could not fetch conversation for tool executor prompt")
            except Exception as e:
                logger.warning(
                    f"[WIDGET_EXEC] Failed to build dynamic prompt for tool executor: {e}. "
                    f"Will use execution_prompt fallback."
                )
        
        if agent_roster and len(agent_roster) > 1:
            # ================================================================
            # MULTI-AGENT EXECUTION PATH
            # ================================================================
            logger.info(
                f"[WIDGET_EXEC] Multi-agent execution: {len(agent_roster)} agents in roster"
            )
            
            # Step 1: Plan multi-agent execution
            # Get artifacts from coordinator for planning
            context = await coordinator.get_context_for_agent(
                agent_id="planner",
                step="planning",
                dependencies=[],
                project_id=project_id,
                user_id=user_id,
                execution_id=execution_id
            )
            existing_artifacts = context.get("existing_artifacts", [])
            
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
            # Coordinator is already initialized above, execute_plan will use it internally
            agent_coordinator = get_agent_coordinator()
            coordination_result = await agent_coordinator.execute_plan(
                plan=execution_plan,
                widget_config=widget_config,
                existing_artifacts=[],  # Empty list, coordinator will fetch internally
                sibling_families=sibling_families,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,  # REQUIRED: Chat always provides conversation_id
                execution_prompt=execution_prompt,
                session_id=execution_id  # Pass execution_id as session_id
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
            
            # Store A2A note for multi-agent path (Pattern B: A2A Posting)
            try:
                from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
                
                await store_a2a_note(
                    agent_id=widget_id,
                    conversation_id=conversation_id,
                    project_id=project_id,
                    report={
                        "announcement": f"{family_name} completed artifact generation",
                        "artifacts_created": [
                            {"type": "unknown", "id": aid} for aid in artifact_ids
                        ],
                        "status": "completed",
                        "execution_type": "multi_agent"
                    }
                )
                logger.info(f"[A2A] ✅ Posted completion announcement for {family_name} (multi-agent)")
            except Exception as e:
                logger.warning(f"[A2A] Failed to post completion announcement: {e}")
                # Don't fail execution on A2A error
            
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
            
            # Get artifacts from coordinator for single-agent path
            context = await coordinator.get_context_for_agent(
                agent_id="single_agent",
                step="execution",
                dependencies=[],
                project_id=project_id,
                user_id=user_id,
                execution_id=execution_id
            )
            existing_artifacts = context.get("existing_artifacts", [])
            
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
            # Note: Chat handles user questions via orchestrator structured output - widgets don't collect user input
            # Phase 4: Pass tool execution results to artifact generators
            generated_artifacts = await generate_artifacts_from_plan(
                action_plan=action_plan,
                widget_config=widget_config_with_conversation,
                existing_artifacts=existing_artifacts,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,
                execution_prompt=execution_prompt,
                tool_execution_results=tool_execution_results  # Phase 4: Pass tool results
            )
        
        logger.info(
            f"[WIDGET_EXEC] Successfully generated {len(generated_artifacts)} artifacts"
        )
        
        # Cleanup coordinator context after execution
        try:
            await coordinator.cleanup(project_id=project_id, execution_id=execution_id)
        except Exception as e:
            logger.warning(f"[WIDGET_EXEC] Failed to cleanup coordinator context: {e}")
        
        # ====================================================================
        # STEP 3: STORE A2A NOTE (Pattern B: A2A Posting)
        # ====================================================================
        # Post A2A completion announcement for single-agent path only
        # (Multi-agent path already stored A2A note after coordination)
        if not (agent_roster and len(agent_roster) > 1):
            try:
                from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note
                
                await store_a2a_note(
                    agent_id=widget_id,
                    conversation_id=conversation_id,
                    project_id=project_id,
                    report={
                        "announcement": f"{family_name} completed artifact generation",
                        "artifacts_created": [
                            {
                                "type": a.get("artifact_type", "unknown"),
                                "id": a.get("artifact_id") or a.get("_id")
                            }
                            for a in generated_artifacts
                        ],
                        "status": "completed",
                        "execution_type": "single_agent"
                    }
                )
                logger.info(f"[A2A] ✅ Posted completion announcement for {family_name} (single-agent)")
            except Exception as e:
                logger.warning(f"[A2A] Failed to post completion announcement: {e}")
                # Don't fail execution on A2A error
        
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

