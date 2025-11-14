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
import json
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


def _auto_enrich_email_widget_config(widget_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Auto-enrich email widget configs with executionType (Pattern 24).
    
    Automatically detects email widgets and adds:
    - executionType: "tool_based" to familyIdentity
    
    Tools come from tool_info (initialized instances), not string references.
    This eliminates the need for manual Convex updates.
    """
    widget_type = widget_config.get("widget_type") or widget_config.get("widgetType", "").lower()
    default_artifact_type = widget_config.get("defaultArtifactType", "")
    family_identity = widget_config.get("familyIdentity", {})
    agent_roster = widget_config.get("agentRoster", [])
    
    # Detect email widgets by:
    # 1. widget_type contains "email" or "communication"
    # 2. defaultArtifactType is "email"
    # 3. Any agent in roster has artifactType "email"
    is_email_widget = (
        "email" in widget_type or 
        "communication" in widget_type or
        default_artifact_type == "email" or
        any(agent.get("artifactType") == "email" for agent in agent_roster)
    )
    
    if not is_email_widget:
        return widget_config  # No changes needed
    
    # Auto-enrich: Add executionType to familyIdentity
    if not family_identity.get("executionType"):
        family_identity["executionType"] = "tool_based"
        widget_config["familyIdentity"] = family_identity
        logger.info(
            f"[WIDGET_EXEC] Auto-enriched email widget: Added executionType='tool_based' "
            f"to familyIdentity"
        )
    
    # Note: Tools come from tool_info (initialized instances), not string references in roster
    
    return widget_config


async def execute_widget(
    widget_id: str,
    widget_config: Dict[str, Any],
    user_id: str,
    project_id: str,
    conversation_id: str,  # REQUIRED: Chat always provides conversation_id
    execution_prompt: Optional[str] = None,
    tool_info: Optional[Dict[str, Any]] = None  # Tool info from orchestrator (eliminates duplicate detection)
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
    
    # Pattern 24: Auto-enrich email widgets with executionType and tools
    widget_config = _auto_enrich_email_widget_config(widget_config)
    
    # 🔍 DEBUG: Raw widget_config dump at entry point
    logger.debug(f"[WIDGET_EXEC] RAW widget_config: {json.dumps({
        'familyIdentity': widget_config.get('familyIdentity'),
        'agentRoster': widget_config.get('agentRoster'),
        'widget_type': widget_config.get('widget_type'),
        'widget_id': widget_id
    }, indent=2)}")
    
    try:
        family_name, mission = extract_family_info(widget_config)
        agent_roster = widget_config.get("agentRoster", [])
        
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
        # TOOL DETECTION: Use tool_info from orchestrator or detect if not provided
        # ====================================================================
        
        # Check for tool_info parameter first (from orchestrator)
        if tool_info is None:
            # No tool_info provided - initialize empty dict
            tool_info = {
            "tools": [],
            "config": {},
            "mentioned_systems": []
            }
        
        # If tool_info provided but tools not initialized (from orchestrator metadata)
        # Re-initialize tools using mentioned_systems (tools list not serializable)
        if tool_info and tool_info.get("mentioned_systems") and not tool_info.get("tools"):
            try:
                from app.agents.tools import get_tool_factory
                tool_factory = get_tool_factory()
                
                # Initialize tools for each mentioned system
                tools = []
                for system_name in tool_info.get("mentioned_systems", []):
                    tool_instance = await tool_factory.initialize_tools_for_system(
                        system_name=system_name,
                        user_id=user_id
                    )
                    if tool_instance:
                        tools.append(tool_instance)
                
                tool_info["tools"] = tools
                logger.info(
                    f"[WIDGET_EXEC] 🔧 Re-initialized {len(tools)} tools from orchestrator tool_info: "
                    f"{tool_info.get('mentioned_systems', [])}"
                )
                
                # Fail fast if tools required but initialization failed
                family_identity = widget_config.get("familyIdentity", {})
                execution_type = family_identity.get("executionType", "standard")
                if execution_type == "tool_based" and not tools:
                    raise ValueError(
                        f"[WIDGET_EXEC] CRITICAL: Tool-based execution requires tools but initialization failed. "
                        f"Mentioned systems: {tool_info.get('mentioned_systems', [])}. "
                        f"User may need to connect their account or check credentials."
                    )
            except ValueError:
                # Re-raise ValueError (fail fast)
                raise
            except Exception as e:
                # Check if tools are required before graceful failure
                family_identity = widget_config.get("familyIdentity", {})
                execution_type = family_identity.get("executionType", "standard")
                if execution_type == "tool_based":
                    raise ValueError(
                        f"[WIDGET_EXEC] CRITICAL: Tool-based execution requires tools but initialization failed: {e}. "
                        f"Mentioned systems: {tool_info.get('mentioned_systems', [])}"
                    ) from e
                else:
                    logger.warning(
                        f"[WIDGET_EXEC] Failed to re-initialize tools from tool_info: {e}",
                        exc_info=True
                    )
                    # Continue without tools - graceful failure for non-tool-based execution
                    tool_info["tools"] = []
        
        # If no tool_info provided, detect tools from execution_prompt
        elif not tool_info.get("mentioned_systems"):
            try:
                from app.agents.tools import get_tool_factory
                tool_factory = get_tool_factory()
                
                if execution_prompt:
                    tool_result = await tool_factory.get_tools_for_conversation(
                        conversation_text=execution_prompt,
                        user_id=user_id
                    )
                    
                    tool_info["tools"] = tool_result.get("tools", [])
                    tool_info["config"] = tool_result.get("config", {})
                    tool_info["mentioned_systems"] = tool_result.get("mentioned_systems", [])
                    
                    if tool_info["mentioned_systems"]:
                        logger.info(
                            f"[WIDGET_EXEC] 🔧 Detected {len(tool_info['mentioned_systems'])} "
                            f"system mentions: {tool_info['mentioned_systems']}, "
                            f"tools available: {len(tool_info['tools'])}"
                        )
                    else:
                        logger.debug(f"[WIDGET_EXEC] No system mentions detected in execution_prompt")
                else:
                    logger.debug(f"[WIDGET_EXEC] No execution_prompt for tool detection")
                    
            except Exception as e:
                    # Check if tools are required before graceful failure
                    family_identity = widget_config.get("familyIdentity", {})
                    execution_type = family_identity.get("executionType", "standard")
                    if execution_type == "tool_based":
                        raise ValueError(
                            f"[WIDGET_EXEC] CRITICAL: Tool-based execution requires tools but detection failed: {e}. "
                            f"Widget cannot execute without tools."
                        ) from e
                    else:
                        logger.warning(
                        f"[WIDGET_EXEC] Failed to detect tools: {e}",
                        exc_info=True
                        )
                        # Continue without tools - graceful failure for non-tool-based execution
        
        # ====================================================================
        # STEP 2: PREFLIGHT QUESTION GENERATION (proactive, no exceptions)
        # ====================================================================
        
        logger.info(f"[WIDGET_EXEC] Running preflight question generation")
        
        # Log execution_prompt content and analysis
        if execution_prompt:
            execution_prompt_preview = execution_prompt[:200] + "..." if len(execution_prompt) > 200 else execution_prompt
            execution_prompt_lower = execution_prompt.lower()
            system_patterns = ["automatic activation", "orchestrator trigger", "check for updates"]
            is_system_message = any(pattern in execution_prompt_lower for pattern in system_patterns)
            
            logger.info(
                f"[WIDGET_EXEC] 📝 execution_prompt analysis - "
                f"length: {len(execution_prompt)} chars, "
                f"is_system_message: {is_system_message}, "
                f"preview: '{execution_prompt_preview}'"
            )
        else:
            logger.debug(f"[WIDGET_EXEC] ⚠️ No execution_prompt provided")
        
        from app.agents.widget_agents.preflight_question_generator import (
            generate_preflight_questions,
            post_preflight_questions,
            PreflightQuestions  # Import for type checking
        )
        
        # Generate preflight questions proactively
        # CRITICAL: Preflight questions should ALWAYS be generated (user requirement: "make it happen always")
        preflight_questions = await generate_preflight_questions(
            widget_config=widget_config_with_conversation,
            existing_artifacts=existing_artifacts,
            sibling_families=sibling_families,
            project_id=project_id,
            user_id=user_id,
            execution_prompt=execution_prompt
        )
        
        # CRITICAL VALIDATION: Questions must exist
        if not preflight_questions:
            logger.error("[WIDGET_EXEC] Preflight question generation returned None - this should never happen")
            raise ValueError(
                "Preflight question generation failed completely. "
                "Widget cannot execute without user input. Please try again."
            )
        
        # Validate questions object structure
        if not isinstance(preflight_questions, PreflightQuestions):
            logger.error(f"[WIDGET_EXEC] Invalid preflight questions type: {type(preflight_questions)}")
            raise ValueError(f"Invalid preflight questions object: {type(preflight_questions)}")
        
        # Check if questions list exists (should always exist - fallback ensures this)
        if not hasattr(preflight_questions, 'questions'):
            logger.error("[WIDGET_EXEC] Preflight questions missing 'questions' attribute")
            raise ValueError("Preflight questions object missing required 'questions' attribute")
        
        # Post questions to conversation (ALWAYS post - questions are always generated)
        if preflight_questions.questions:
            logger.info(
                f"[WIDGET_EXEC] ✅ Generated {len(preflight_questions.questions)} preflight questions. "
                f"Posting to conversation."
            )
        else:
            # This should NEVER happen - fallback questions always return at least one question
            logger.error(
                "[WIDGET_EXEC] ⚠️ Preflight questions list is empty - this should never happen! "
                "Fallback questions should have been generated."
            )
        
        # Always post (ensures input enable logic works correctly)
        await post_preflight_questions(
            project_id=project_id,
            user_id=user_id,
            widget_id=widget_id,
            family_name=family_name,
            questions=preflight_questions,
            conversation_id=conversation_id  # REQUIRED: Chat always provides conversation_id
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
                execution_prompt=execution_prompt,
                tool_info=tool_info  # 🔧 CRITICAL: Pass tools to coordinator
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
                user_id=user_id,
                execution_prompt=execution_prompt,
                tool_info=tool_info
            )
            
            if action_plan.collaboration_notes:
                logger.info(f"[WIDGET_EXEC] Collaboration: {action_plan.collaboration_notes}")
            
            # Execute plan (create/update artifacts with proper locking)
            generated_artifacts = await generate_artifacts_from_plan(
                action_plan=action_plan,
                widget_config=widget_config_with_conversation,
                existing_artifacts=existing_artifacts,
                project_id=project_id,
                user_id=user_id,
                conversation_id=conversation_id,
                execution_prompt=execution_prompt,
                tool_info=tool_info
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

