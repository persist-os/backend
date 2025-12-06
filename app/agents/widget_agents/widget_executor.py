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
    track_prompt_effectiveness,
    extract_family_info,
    extract_artifact_title
)
from app.services.unified_artifact_orchestrator import get_unified_artifact_orchestrator
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
from app.agents.widget_agents.artifact_generator import generate_artifacts_from_plan
# Removed: AgentExecutionPlanner replaced by UnifiedArtifactOrchestrator
# ✅ REMOVED: TeamLeaderCoordinator (Phase 3.5) - Replaced by lattice coordination
from app.services.widget_context_coordinator import get_widget_context_coordinator
from app.services.tool_assignment_service import get_tool_assignment_service
from app.convex_toolkit.api.actions_convex import create_action
from app.lattice.models.measurement import Measurement
from app.lattice.core.state_manager import get_state_manager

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
        # STEP 1.5: TOOL INITIALIZATION (if widget has assigned tool) - PT:43, PT:5
        # ====================================================================
        # Phase 2: Extract and initialize tool, pass directly to artifact generator (no A2A notes workaround)
        
        assigned_tool = widget_config.get("assignedTool") or widget_config.get("assigned_tool")
        tool_instance = None
        
        if assigned_tool:
            logger.info(f"[WIDGET_EXEC] 🔧 Widget has assigned tool: {assigned_tool} | Widget: {widget_id}")
            try:
                from app.services.tool_initialization_service import initialize_tool
                
                # Initialize tool for user (passed directly to artifact generator)
                tool_instance = await initialize_tool(assigned_tool, user_id)
                
                if tool_instance:
                    tool_type = type(tool_instance).__name__
                    tool_methods = [m for m in dir(tool_instance) if not m.startswith('_') and callable(getattr(tool_instance, m))]
                    logger.info(
                        f"[WIDGET_EXEC] ✅ Initialized tool: {assigned_tool} | "
                        f"Type: {tool_type} | "
                        f"Methods: {tool_methods[:5]} | "
                        f"Passing to artifact generator"
                    )
                else:
                    logger.warning(f"[WIDGET_EXEC] ❌ Failed to initialize tool: {assigned_tool} | Returned None")
            except Exception as e:
                logger.error(
                    f"[WIDGET_EXEC] ❌ Tool initialization failed: {assigned_tool} | "
                    f"Error: {e} | Widget: {widget_id}",
                    exc_info=True
                )
                # Continue without tool (graceful degradation)
        
        # ====================================================================
        # STEP 2: ARTIFACT GENERATION (widget has enough info)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Family has sufficient information, proceeding")
        
        # Check if widget has multi-agent roster
        agent_roster = widget_config.get("agentRoster", [])
        
        # ====================================================================
        # PHASE 2: Create tool assignment plan (centralized service)
        # ====================================================================
        service = get_tool_assignment_service()
        assignment_plan = await service.create_assignment_plan(
            widget_config=widget_config,
            agent_roster=agent_roster,
            user_id=user_id,
            conversation_id=conversation_id
        )
        
        # Extract tool_instances from plan for backward compatibility
        # Note: Coordinator now uses assignment_plan internally, but tool_instances
        # kept for backward compatibility (can be removed in future cleanup)
        tool_instances: Dict[str, Any] = {}
        if agent_roster:
            for agent in agent_roster:
                agent_id = agent.get("agentId")
                if agent_id:
                    tool_instance = assignment_plan.get_tool_for_agent(agent_id)
                    if tool_instance:
                        tool_instances[agent_id] = tool_instance
        
        # ====================================================================
        # UNIFIED PLANNING (replaces plan_artifact_actions + AgentExecutionPlanner)
        # ====================================================================
        # Get artifacts from coordinator for unified planning
        context = await coordinator.get_context_for_agent(
            agent_id="planner",
            step="planning",
            dependencies=[],
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id
        )
        existing_artifacts = context.get("existing_artifacts", [])
        
        # Use unified orchestrator (replaces fragmented planning)
        unified_orchestrator = get_unified_artifact_orchestrator()
        unified_plan = await unified_orchestrator.orchestrate_artifact_generation(
            widget_config=widget_config_with_conversation,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            execution_prompt=execution_prompt
        )
        
        logger.info(
            f"[WIDGET_EXEC] Unified plan: {len(unified_plan.artifacts)} artifacts, "
            f"{len(unified_plan.agents)} agents"
        )
        
        if unified_plan.collaboration_notes:
            logger.info(f"[WIDGET_EXEC] Collaboration: {unified_plan.collaboration_notes}")
        
        if agent_roster and len(agent_roster) > 1:
            # ================================================================
            # MULTI-AGENT EXECUTION PATH
            # ================================================================
            logger.info(
                f"[WIDGET_EXEC] Multi-agent execution: {len(agent_roster)} agents in roster"
            )
            
            # Convert unified plan to AgentExecutionPlan for AgentCoordinator (lattice-compatible)
            from app.models.agent_coordination import AgentExecutionPlan, AgentExecutionStep
            execution_steps = []
            for agent_step in unified_plan.agents:
                # Provide required fields that UnifiedAgentStep doesn't have
                # (these were previously set by AgentExecutionPlanner)
                execution_step = AgentExecutionStep(
                    agent_id=agent_step.agent_id,
                    role_name=agent_step.role_name,
                    artifact_type=agent_step.artifact_type,
                    assigned_artifact_id=agent_step.assigned_artifact_id,
                    dependencies=agent_step.dependencies,
                    execution_order=agent_step.execution_order,
                    # Required fields with defaults (unified plan already decided to include these agents)
                    spawn_condition="always",  # Unified plan already decided which agents to include
                    should_spawn=True,  # Agents in unified plan should spawn
                    output_key=agent_step.agent_id,  # Use agent_id as output key
                    responsibilities=[f"Execute {agent_step.role_name} role"]  # Default responsibility
                )
                execution_steps.append(execution_step)
            
            execution_plan = AgentExecutionPlan(
                widget_id=widget_config.get("_id") or widget_config.get("widget_id") or widget_id,
                family_name=family_name,
                steps=execution_steps,
                total_agents=len(execution_steps),
                core_agents=len(execution_steps),  # All agents in unified plan are core
                specialist_agents=0,  # Unified plan doesn't distinguish core vs specialist
                has_dependencies=any(step.dependencies for step in execution_steps),
                max_depth=max([len(step.dependencies) for step in execution_steps], default=0)
            )
            
            logger.info(
                f"[WIDGET_EXEC] Execution plan: {execution_plan.total_agents} agents, "
                f"{execution_plan.core_agents} core, {execution_plan.specialist_agents} specialists"
            )
            
            # Step 2: Emit widget execution measurement to lattice (Phase 2.1)
            try:
                agent_roster = widget_config.get("agentRoster", [])
                payload = {
                    "execution_id": execution_id,
                    "widget_id": widget_id,
                    "widget_config": widget_config,
                    "project_id": project_id,
                    "user_id": user_id,
                    "conversation_id": conversation_id,
                    "agent_roster": agent_roster,
                    "execution_prompt": execution_prompt,
                    "execution_plan": {
                        "total_agents": execution_plan.total_agents,
                        "core_agents": execution_plan.core_agents,
                        "specialist_agents": execution_plan.specialist_agents,
                        "has_dependencies": execution_plan.has_dependencies,
                        "max_depth": execution_plan.max_depth,
                        "steps": [
                            {
                                "agent_id": step.agent_id,
                                "role_name": step.role_name,
                                "dependencies": step.dependencies,
                                "artifact_type": step.artifact_type,
                            }
                            for step in execution_plan.steps
                        ],
                    },
                }
                
                measurement = Measurement(
                    source_agent="widget",
                    target_agents=["widget"],  # WidgetAgent listens to widget measurements
                    payload=payload,
                    ttl=300,  # 5 minutes TTL (widget execution can take time)
                    conversation_id=conversation_id,
                    project_id=project_id,
                )
                
                state_manager = await get_state_manager()
                emitted = await state_manager.emit_measurement(
                    agent_type="widget",
                    measurement=measurement,
                    conversation_id=conversation_id
                )
                
                if emitted:
                    logger.info(
                        f"[WIDGET_EXEC] ✅ Emitted widget execution measurement {measurement.measurement_id} "
                        f"for widget: {widget_id}, execution: {execution_id}, "
                        f"conversation: {conversation_id}, project: {project_id}"
                    )
                else:
                    logger.warning(
                        f"[WIDGET_EXEC] ⚠️ Failed to emit widget execution measurement "
                        f"for widget: {widget_id}, execution: {execution_id}"
                    )
            except Exception as e:
                # Non-blocking: Don't fail widget execution if measurement emission fails
                logger.error(
                    f"[WIDGET_EXEC] Error emitting widget execution measurement: {e}",
                    exc_info=True
                )
            
            # Step 3: Wait for WidgetAgent to process measurement and complete (Phase 2.3)
            # WidgetAgent receives measurement via pattern subscription and coordinates execution
            # Wait for completion measurement from WidgetAgent
            coordination_result = await _wait_for_widget_agent_completion(
                execution_id=execution_id,
                widget_id=widget_id,
                conversation_id=conversation_id,
                timeout_seconds=300  # 5 minutes timeout (widget execution can take time)
            )
            
            if not coordination_result:
                logger.error(
                    f"[WIDGET_EXEC] WidgetAgent completion timeout or failure "
                    f"for widget: {widget_id}, execution: {execution_id}"
                )
                # Return error result
                return {
                    "output_id": execution_id,
                    "artifacts": [],
                    "project_id": project_id,
                    "widget_id": widget_id,
                    "status": "failed",
                    "error": "WidgetAgent completion timeout or failure"
                }
            
            # Extract results from WidgetAgent completion measurement
            result_payload = coordination_result.get("payload", {})
            agent_outputs = result_payload.get("agent_outputs", {})
            artifact_ids = result_payload.get("artifact_ids", [])
            execution_time = result_payload.get("execution_time_seconds", 0)
            
            logger.info(
                f"[WIDGET_EXEC] Multi-agent execution complete (via lattice): "
                f"{len(agent_outputs)} agents, "
                f"{len(artifact_ids)} artifacts created, "
                f"{execution_time:.2f}s"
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
            
            # Convert unified plan to ArtifactActionPlan for generate_artifacts_from_plan
            from app.agents.widget_agents.widget_operation_helpers import ArtifactActionPlan, ArtifactAction
            artifact_actions = []
            for unified_action in unified_plan.artifacts:
                artifact_action = ArtifactAction(
                    action=unified_action.action,
                    artifact_type=unified_action.artifact_type,
                    artifact_id=unified_action.artifact_id,
                    reason=unified_action.reason
                )
                artifact_actions.append(artifact_action)
            
            action_plan = ArtifactActionPlan(
                actions=artifact_actions,
                collaboration_notes=unified_plan.collaboration_notes,
                announcement=unified_plan.announcement
            )
            
            # Execute plan (create/update artifacts with proper locking)
            # Note: Chat handles user questions via orchestrator structured output - widgets don't collect user input
            # Phase 2: Pass initialized tool directly to artifact generator (no A2A notes workaround)
            generated_artifacts = await generate_artifacts_from_plan(
                action_plan=action_plan,
                widget_config=widget_config_with_conversation,
                existing_artifacts=existing_artifacts,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,
                execution_prompt=execution_prompt,
                tools=[tool_instance] if tool_instance else None  # Phase 2: Direct tool injection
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


async def _wait_for_widget_agent_completion(
    execution_id: str,
    widget_id: str,
    conversation_id: str,
    timeout_seconds: float = 300.0
) -> Optional[Measurement]:
    """
    Wait for WidgetAgent completion measurement.
    
    Subscribes to widget completion channel temporarily and waits for completion measurement
    matching the execution_id.
    
    Args:
        execution_id: Execution ID to wait for
        widget_id: Widget ID
        conversation_id: Conversation ID
        timeout_seconds: Timeout in seconds
        
    Returns:
        Completion measurement if found, None if timeout
    """
    from app.lattice.infrastructure.redis_pubsub import subscribe_to_channels, unsubscribe_from_channels
    from app.lattice.models.measurement import Measurement
    
    # Subscribe to widget completion channel
    channel = f"lattice:measurement:widget:{conversation_id}"
    completion_measurement = None
    
    try:
        # Use asyncio.wait_for to enforce timeout
        async def _wait_for_measurement():
            nonlocal completion_measurement
            async for measurement in subscribe_to_channels([channel]):
                # Check if this is the completion measurement for our execution
                payload = measurement.payload
                if (
                    payload.get("execution_id") == execution_id
                    and payload.get("widget_id") == widget_id
                    and payload.get("status") == "completed"
                ):
                    logger.info(
                        f"[WIDGET_EXEC] Received WidgetAgent completion measurement "
                        f"for execution: {execution_id}"
                    )
                    completion_measurement = measurement
                    break  # Break out of async for loop
        
        # Wait with timeout
        await asyncio.wait_for(_wait_for_measurement(), timeout=timeout_seconds)
        
    except asyncio.TimeoutError:
        logger.warning(
            f"[WIDGET_EXEC] Timeout waiting for WidgetAgent completion "
            f"(execution_id: {execution_id}, timeout: {timeout_seconds}s)"
        )
    except Exception as e:
        logger.error(
            f"[WIDGET_EXEC] Error waiting for WidgetAgent completion: {e}",
            exc_info=True
        )
    finally:
        # Unsubscribe from channel
        try:
            await unsubscribe_from_channels([channel])
        except Exception as e:
            logger.warning(
                f"[WIDGET_EXEC] Error unsubscribing from channel {channel}: {e}"
            )
    
    return completion_measurement

