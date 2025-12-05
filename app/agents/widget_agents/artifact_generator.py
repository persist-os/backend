"""
Artifact Generator - Handles artifact creation and updates from action plans.

Extracted from artifact_executor_v2.py for cleaner architecture.
Uses Universal Prompt System with Convex prompts.
"""

import logging
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.artifact_registry import ArtifactRegistry
from app.agents.shared.precision_context_system import PrecisionContextSystem
from app.services.artifact_lock_service import get_artifact_lock_service
from app.agents.widget_agents.widget_operation_helpers import ArtifactActionPlan, extract_artifact_title

logger = logging.getLogger(__name__)


def _build_tool_usage_instructions(tools: Optional[List[Any]]) -> str:
    """
    Build tool usage instructions for prompts when tools are available.
    
    Phase 4: Explicit tool usage instructions to ensure agents use tools.
    """
    if not tools:
        return ""
    
    tool_names = [getattr(tool, '__name__', str(type(tool).__name__)) for tool in tools]
    
    instructions = f"""
**🔧 AVAILABLE TOOLS (CRITICAL - USE THESE):**
You have {len(tools)} tool(s) available: {', '.join(tool_names)}

**MANDATORY TOOL USAGE:**
1. **YOU MUST USE THE TOOLS** to fetch real data before generating the artifact
2. **DO NOT generate placeholder data** - use tools to get actual information
3. **Call the tools FIRST**, then use the tool results to populate the artifact
4. **Example:** If you have GmailTools, call it to fetch emails BEFORE creating the summary artifact
5. **Tool results are REAL DATA** - use them to populate artifact fields with actual values

**CRITICAL:** If your responsibilities mention fetching data (emails, files, etc.), YOU MUST USE THE TOOLS. Do not generate placeholder or 'Unknown' values.
"""
    return instructions.strip()


def _validate_artifact_schema(
    artifact_data: Dict[str, Any],
    artifact_type: str,
    data_model: Dict[str, Any]
) -> Tuple[bool, Optional[str]]:
    """
    Validate artifact data structure matches frontend expectations.
    
    🔴 CRITICAL FIX (TASK 1.1): Schema validation BEFORE saving artifacts.
    Prevents invalid artifacts from being saved, ensuring frontend can always render.
    
    Args:
        artifact_data: The artifact's data field (dict or list)
        artifact_type: Artifact type (summary, tracker, timeline, analysis, report, structured_list)
        data_model: The artifact's dataModel field
    
    Returns:
        Tuple of (is_valid, error_message)
        - is_valid: True if structure matches expectations
        - error_message: None if valid, error description if invalid
    """
    errors = []
    
    # Validate required fields per artifact type
    if artifact_type == "summary":
        # Summary artifacts: data.keyMetrics must exist (object), data_model.metrics must be array
        if not isinstance(artifact_data, dict):
            errors.append(f"summary artifact: data must be dict, got {type(artifact_data).__name__}")
        elif "keyMetrics" not in artifact_data:
            errors.append("summary artifact: data.keyMetrics is required (object with metric keys)")
        elif not isinstance(artifact_data.get("keyMetrics"), dict):
            errors.append(f"summary artifact: data.keyMetrics must be dict, got {type(artifact_data.get('keyMetrics')).__name__}")
        
        # Validate data_model.metrics is array
        if not isinstance(data_model.get("metrics"), list):
            errors.append("summary artifact: data_model.metrics must be array")
        else:
            # Validate key matching: All keys in data.keyMetrics must have corresponding definitions in data_model.metrics
            key_metrics = artifact_data.get("keyMetrics", {})
            metrics_definitions = data_model.get("metrics", [])
            metric_keys = {m.get("key") or m.get("id") for m in metrics_definitions if isinstance(m, dict)}
            
            for key in key_metrics.keys():
                if key not in metric_keys:
                    errors.append(f"summary artifact: data.keyMetrics['{key}'] has no corresponding definition in data_model.metrics")
    
    elif artifact_type == "tracker":
        # Tracker artifacts: data.entries must exist (array), data_model.trackers must be array
        if not isinstance(artifact_data, dict):
            errors.append(f"tracker artifact: data must be dict, got {type(artifact_data).__name__}")
        elif "entries" not in artifact_data:
            errors.append("tracker artifact: data.entries is required (array of tracker entries)")
        elif not isinstance(artifact_data.get("entries"), list):
            errors.append(f"tracker artifact: data.entries must be array, got {type(artifact_data.get('entries')).__name__}")
        
        # Validate data_model.trackers is array
        if not isinstance(data_model.get("trackers"), list):
            errors.append("tracker artifact: data_model.trackers must be array")
        else:
            # Validate key matching: All keys in data.entries[].values must have corresponding definitions in data_model.trackers
            entries = artifact_data.get("entries", [])
            trackers_definitions = data_model.get("trackers", [])
            tracker_keys = {t.get("key") or t.get("id") for t in trackers_definitions if isinstance(t, dict)}
            
            for entry in entries:
                if isinstance(entry, dict) and "values" in entry:
                    entry_values = entry.get("values", {})
                    if isinstance(entry_values, dict):
                        for key in entry_values.keys():
                            if key not in tracker_keys:
                                errors.append(f"tracker artifact: data.entries[].values['{key}'] has no corresponding definition in data_model.trackers")
    
    elif artifact_type == "timeline":
        # Timeline artifacts: data.events must exist (array), data_model.eventTypes must be array
        if not isinstance(artifact_data, dict):
            errors.append(f"timeline artifact: data must be dict, got {type(artifact_data).__name__}")
        elif "events" not in artifact_data:
            errors.append("timeline artifact: data.events is required (array of timeline events)")
        elif not isinstance(artifact_data.get("events"), list):
            errors.append(f"timeline artifact: data.events must be array, got {type(artifact_data.get('events')).__name__}")
        
        # Validate data_model.eventTypes is array
        if not isinstance(data_model.get("eventTypes"), list):
            errors.append("timeline artifact: data_model.eventTypes must be array")
    
    elif artifact_type == "analysis":
        # Analysis artifacts: data.insights must exist (array)
        if not isinstance(artifact_data, dict):
            errors.append(f"analysis artifact: data must be dict, got {type(artifact_data).__name__}")
        elif "insights" not in artifact_data:
            errors.append("analysis artifact: data.insights is required (array of insight objects)")
        elif not isinstance(artifact_data.get("insights"), list):
            errors.append(f"analysis artifact: data.insights must be array, got {type(artifact_data.get('insights')).__name__}")
    
    elif artifact_type == "report":
        # Report artifacts: data.markdown or data.sections must exist
        if not isinstance(artifact_data, dict):
            errors.append(f"report artifact: data must be dict, got {type(artifact_data).__name__}")
        elif "markdown" not in artifact_data and "sections" not in artifact_data:
            errors.append("report artifact: data.markdown or data.sections is required")
        elif "markdown" in artifact_data and not isinstance(artifact_data.get("markdown"), str):
            errors.append(f"report artifact: data.markdown must be string, got {type(artifact_data.get('markdown')).__name__}")
        elif "sections" in artifact_data and not isinstance(artifact_data.get("sections"), list):
            errors.append(f"report artifact: data.sections must be array, got {type(artifact_data.get('sections')).__name__}")
    
    elif artifact_type == "structured_list":
        # Structured list artifacts: data must be array, data_model.fields must be array
        if not isinstance(artifact_data, list):
            errors.append(f"structured_list artifact: data must be array, got {type(artifact_data).__name__}")
        
        # Validate data_model.fields is array
        if not isinstance(data_model.get("fields"), list):
            errors.append("structured_list artifact: data_model.fields must be array")
    
    else:
        # Unknown artifact type - log warning but don't fail validation
        logger.warning(f"[SCHEMA_VALIDATION] Unknown artifact type: {artifact_type}. Skipping validation.")
        return True, None
    
    if errors:
        error_message = f"Schema validation failed for {artifact_type} artifact: {'; '.join(errors)}"
        logger.error(f"[SCHEMA_VALIDATION] {error_message}")
        return False, error_message
    
    return True, None


def _normalize_artifact_data(
    artifact_data: Dict[str, Any],
    artifact_type: str
) -> Dict[str, Any]:
    """
    Normalize data structures to match frontend expectations BEFORE validation.
    
    🔴 CRITICAL FIX (TASK 1.2): Normalize common mismatches automatically.
    Fixes 80% of data structure issues by handling common LLM mistakes.
    
    Args:
        artifact_data: The artifact's data field (may have wrong field names)
        artifact_type: Artifact type (summary, tracker, timeline, analysis, report, structured_list)
    
    Returns:
        Normalized artifact_data dict with correct field names
    """
    if not isinstance(artifact_data, dict):
        # If data is not a dict, return as-is (structured_list uses list, handled separately)
        return artifact_data
    
    normalized = artifact_data.copy()
    
    # Handle common mismatches per artifact type
    if artifact_type == "summary":
        # Common mistake: LLM generates "metrics" instead of "keyMetrics"
        if "metrics" in normalized and "keyMetrics" not in normalized:
            logger.info("[NORMALIZE] Converting data.metrics → data.keyMetrics for summary artifact")
            normalized["keyMetrics"] = normalized.pop("metrics")
        
        # Ensure keyMetrics is a dict (not list or other type)
        if "keyMetrics" in normalized and not isinstance(normalized["keyMetrics"], dict):
            if isinstance(normalized["keyMetrics"], list):
                # Convert list to dict (assume list of {key, value} objects)
                logger.info("[NORMALIZE] Converting data.keyMetrics from list to dict for summary artifact")
                key_metrics_dict = {}
                for item in normalized["keyMetrics"]:
                    if isinstance(item, dict):
                        key = item.get("key") or item.get("id") or item.get("name")
                        value = item.get("value")
                        if key:
                            key_metrics_dict[key] = value
                normalized["keyMetrics"] = key_metrics_dict
            else:
                # Unknown type - initialize empty dict
                logger.warning(f"[NORMALIZE] data.keyMetrics has unexpected type {type(normalized['keyMetrics'])}. Initializing empty dict.")
                normalized["keyMetrics"] = {}
    
    elif artifact_type == "tracker":
        # Common mistake: LLM generates "trackingEntries" instead of "entries"
        if "trackingEntries" in normalized and "entries" not in normalized:
            logger.info("[NORMALIZE] Converting data.trackingEntries → data.entries for tracker artifact")
            normalized["entries"] = normalized.pop("trackingEntries")
        
        # Ensure entries is a list
        if "entries" in normalized and not isinstance(normalized["entries"], list):
            logger.warning(f"[NORMALIZE] data.entries has unexpected type {type(normalized['entries'])}. Initializing empty list.")
            normalized["entries"] = []
    
    elif artifact_type == "timeline":
        # Common mistake: LLM generates "timelineEvents" instead of "events"
        if "timelineEvents" in normalized and "events" not in normalized:
            logger.info("[NORMALIZE] Converting data.timelineEvents → data.events for timeline artifact")
            normalized["events"] = normalized.pop("timelineEvents")
        
        # Ensure events is a list
        if "events" in normalized and not isinstance(normalized["events"], list):
            logger.warning(f"[NORMALIZE] data.events has unexpected type {type(normalized['events'])}. Initializing empty list.")
            normalized["events"] = []
    
    elif artifact_type == "analysis":
        # Ensure insights is a list
        if "insights" in normalized and not isinstance(normalized["insights"], list):
            logger.warning(f"[NORMALIZE] data.insights has unexpected type {type(normalized['insights'])}. Initializing empty list.")
            normalized["insights"] = []
    
    elif artifact_type == "report":
        # Ensure markdown or sections exists
        if "markdown" not in normalized and "sections" not in normalized:
            # Initialize empty markdown if neither exists
            logger.info("[NORMALIZE] Initializing empty data.markdown for report artifact")
            normalized["markdown"] = ""
    
    # Handle empty structures - initialize with default structures
    if artifact_type == "summary" and not normalized.get("keyMetrics"):
        logger.info("[NORMALIZE] Initializing empty data.keyMetrics for summary artifact")
        normalized["keyMetrics"] = {}
    
    elif artifact_type == "tracker" and not normalized.get("entries"):
        logger.info("[NORMALIZE] Initializing empty data.entries for tracker artifact")
        normalized["entries"] = []
    
    elif artifact_type == "timeline" and not normalized.get("events"):
        logger.info("[NORMALIZE] Initializing empty data.events for timeline artifact")
        normalized["events"] = []
    
    elif artifact_type == "analysis" and not normalized.get("insights"):
        logger.info("[NORMALIZE] Initializing empty data.insights for analysis artifact")
        normalized["insights"] = []
    
    elif artifact_type == "email":
        # Ensure required fields exist
        if "to" not in normalized:
            normalized["to"] = ""
        if "subject" not in normalized:
            normalized["subject"] = ""
        if "body" not in normalized:
            normalized["body"] = ""
        # NOTE: Status, sendHistory, and scheduledSends are now tracked in actions table
        # Do NOT initialize these fields - they are not stored in artifact data
    
    return normalized


async def generate_artifacts_from_plan(
    action_plan: ArtifactActionPlan,
    widget_config: Dict[str, Any],
    existing_artifacts: List[Dict[str, Any]],
    project_id: str,
    user_id: str,
    conversation_id: str,  # REQUIRED: Chat always provides conversation_id
    execution_prompt: Optional[str] = None,
    tools: Optional[List[Any]] = None  # Phase 2: Direct tool injection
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
                        conversation_id=conversation_id,
                        tools=tools  # Phase 2: Direct tool injection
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
                    conversation_id=conversation_id,
                    tools=tools  # Phase 2: Direct tool injection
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
    conversation_id: Optional[str] = None,
    tools: Optional[List[Any]] = None  # Phase 2: Direct tool injection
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
                "execution_context": PromptFormatters.format_execution_context(execution_prompt) + "\n\n" + _build_tool_usage_instructions(tools) if tools else PromptFormatters.format_execution_context(execution_prompt),
                "action": "update" if existing_artifact_id else "create",
                "existing_artifacts": PromptFormatters.format_artifacts_summary(existing_artifacts)
            },
            context_profile=PrecisionContextSystem.get_default_context_profile(
                agent_type="widget_artifact_executor",
                project_id=project_id,
                conversation_id=conversation_id,
                vector_search_limit=10
            ),
            tools=tools,  # Phase 2: Direct tool injection (no A2A notes workaround)
            extract_feedback=True,  # NEW: Extract feedback signals from artifact generation
            # output_schema removed - use manual parsing instead (see PARSING_FIX_COMPLETE.md)
        )
        
        # Phase 4: Enhanced logging for tool execution debugging
        if tools:
            tool_names = [getattr(tool, '__name__', str(type(tool).__name__)) for tool in tools]
            logger.info(
                f"[ARTIFACT_GEN] 🔧 Tools passed to artifact generator: {tool_names} | "
                f"Artifact type: {artifact_type} | Widget: {widget_id}"
            )
            
            # Check if tools were actually called
            if hasattr(result, 'run_output') and hasattr(result.run_output, 'tool_calls'):
                tool_calls = result.run_output.tool_calls or []
                if tool_calls:
                    logger.info(
                        f"[ARTIFACT_GEN] ✅ Tools executed: {len(tool_calls)} calls | "
                        f"Tool names: {[getattr(tc, 'name', 'unknown') for tc in tool_calls]}"
                    )
                else:
                    logger.warning(
                        f"[ARTIFACT_GEN] ⚠️ Tools available but not called | "
                        f"Available tools: {tool_names} | "
                        f"Agent may need explicit instruction to use tools"
                    )
            else:
                logger.warning(
                    f"[ARTIFACT_GEN] ⚠️ Cannot verify tool execution (no tool_calls in run_output) | "
                    f"Tools passed: {tool_names}"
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
                    
                    # Phase 5: Enrich artifact data with actions/links (if tool was used)
                    if tools and hasattr(result, 'run_output'):
                        # CRITICAL: Tool calls are in messages[].tool_calls, NOT run_output.tool_calls
                        tool_calls = []
                        tool_results = []
                        primary_tool_name = None
                        
                        # Extract tool calls from messages (where agno stores them)
                        if hasattr(result.run_output, 'messages'):
                            for msg in result.run_output.messages:
                                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                                    for tc in msg.tool_calls:
                                        # Handle both dict and object formats
                                        if isinstance(tc, dict):
                                            func = tc.get('function', {})
                                            tool_name = func.get('name', 'unknown') if isinstance(func, dict) else 'unknown'
                                            tool_id = tc.get('id', None)
                                        else:
                                            func = getattr(tc, 'function', None)
                                            if func:
                                                tool_name = getattr(func, 'name', 'unknown')
                                                tool_id = getattr(tc, 'id', None)
                                            else:
                                                tool_name = getattr(tc, 'name', 'unknown')
                                                tool_id = getattr(tc, 'id', None)
                                        
                                        if tool_name and tool_name != 'unknown':
                                            tool_calls.append({
                                                'name': tool_name,
                                                'id': tool_id,
                                                'raw': tc
                                            })
                                            if not primary_tool_name:
                                                primary_tool_name = tool_name
                                
                                # Extract tool results from subsequent messages (after tool calls)
                                if hasattr(msg, 'role') and msg.role == 'tool' and hasattr(msg, 'content'):
                                    # Tool result message - content contains the result
                                    tool_result_content = msg.content
                                    if tool_result_content:
                                        try:
                                            import json
                                            # Try to parse as JSON
                                            if isinstance(tool_result_content, str):
                                                tool_result = json.loads(tool_result_content)
                                            else:
                                                tool_result = tool_result_content
                                            
                                            if isinstance(tool_result, (dict, list)):
                                                tool_results.append(tool_result)
                                        except:
                                            # If not JSON, treat as raw result
                                            if isinstance(tool_result_content, str):
                                                tool_results.append({"raw_result": tool_result_content})
                        
                        # Fallback: Check run_output.tool_calls (some formats)
                        if not tool_calls and hasattr(result.run_output, 'tool_calls') and result.run_output.tool_calls:
                            for tc in result.run_output.tool_calls:
                                tool_name = getattr(tc, 'name', None)
                                tool_result = getattr(tc, 'result', None)
                                if tool_name:
                                    tool_calls.append({
                                        'name': tool_name,
                                        'id': None,
                                        'raw': tc
                                    })
                                    if not primary_tool_name:
                                        primary_tool_name = tool_name
                                if tool_result:
                                    if isinstance(tool_result, (dict, list)):
                                        tool_results.append(tool_result)
                        
                        # Enrich if we found tool calls
                        if tool_calls and tool_results:
                            try:
                                from app.services.tool_enrichment_service import get_tool_enrichment_service
                                enrichment_service = get_tool_enrichment_service()
                                
                                # Flatten tool results if list of lists
                                flat_results = []
                                for tr in tool_results:
                                    if isinstance(tr, list):
                                        flat_results.extend(tr)
                                    elif isinstance(tr, dict):
                                        flat_results.append(tr)
                                
                                if flat_results:
                                    # Enrich tool results with actions/links
                                    enriched_tool_results = await enrichment_service.add_actions_and_links(
                                        data_items=flat_results,
                                        tool_name=primary_tool_name,
                                        user_id=user_id
                                    )
                                    
                                    # Merge enriched tool results into artifact data
                                    artifact_data_value = artifact_data.get('data', [])
                                    if isinstance(artifact_data_value, list):
                                        # Match enriched results to artifact data items by name/address
                                        for artifact_item in artifact_data_value:
                                            if isinstance(artifact_item, dict):
                                                # Find matching enriched result
                                                for enriched_item in enriched_tool_results:
                                                    if isinstance(enriched_item, dict):
                                                        # Match by name or address
                                                        artifact_name = artifact_item.get('name', '').lower()
                                                        enriched_name = enriched_item.get('name', '').lower()
                                                        artifact_address = artifact_item.get('address', '').lower()
                                                        enriched_address = enriched_item.get('address', '').lower()
                                                        
                                                        if (artifact_name and enriched_name and artifact_name == enriched_name) or \
                                                           (artifact_address and enriched_address and artifact_address == enriched_address):
                                                            # Merge actions/links from enriched item
                                                            if 'actions' in enriched_item:
                                                                artifact_item['actions'] = enriched_item['actions']
                                                            if 'links' in enriched_item:
                                                                artifact_item['links'] = enriched_item['links']
                                                            break
                                        
                                        artifact_data['data'] = artifact_data_value
                                        logger.info(f"[SINGLE_ARTIFACT] ✅ Enriched artifact data with actions/links for tool: {primary_tool_name} | {len(enriched_tool_results)} items enriched | {len(tool_calls)} tool calls")
                                    else:
                                        logger.warning(f"[SINGLE_ARTIFACT] ⚠️ Artifact data is not a list, cannot merge actions/links | type: {type(artifact_data_value)}")
                                else:
                                    logger.warning(f"[SINGLE_ARTIFACT] ⚠️ No tool results to enrich after flattening | tool_calls: {len(tool_calls)}, tool_results: {len(tool_results)}")
                            except Exception as e:
                                logger.warning(f"[SINGLE_ARTIFACT] ⚠️ Enrichment failed (non-fatal): {e}", exc_info=True)
                                # Continue without enrichment (graceful degradation)
                        elif tools:
                            logger.warning(f"[SINGLE_ARTIFACT] ⚠️ Tools available but no tool calls found | tools: {[getattr(t, '__name__', str(type(t).__name__)) for t in tools]}")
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
            "collaboration_mode": "update" if existing_artifact_id else "create",  # Set collaboration mode based on action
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
        
        # 🔴 CRITICAL FIX (TASK 1.2): Normalize data structure BEFORE validation
        # This fixes common mismatches (e.g., data.metrics → data.keyMetrics)
        if isinstance(artifact_data_content, dict):
            artifact_data_content = _normalize_artifact_data(
                artifact_data=artifact_data_content,
                artifact_type=artifact_type_from_data
            )
            # Update artifact_dict with normalized data
            artifact_dict["data"] = artifact_data_content
        
        # 🔴 CRITICAL FIX (TASK 1.1): Validate artifact schema BEFORE saving
        is_valid, validation_error = _validate_artifact_schema(
            artifact_data=artifact_data_content,
            artifact_type=artifact_type_from_data,
            data_model=artifact_data_model
        )
        
        if not is_valid:
            logger.error(
                f"[SINGLE_ARTIFACT] ❌ Schema validation failed for {artifact_type_from_data} artifact. "
                f"Error: {validation_error}. "
                f"Artifact will NOT be saved to prevent rendering failures."
            )
            return None  # Reject invalid artifacts - don't save malformed data
        
        logger.info(f"[SINGLE_ARTIFACT] ✅ Schema validation passed for {artifact_type_from_data} artifact")
        
        if existing_artifact_id:
            artifact_dict["_id"] = existing_artifact_id
        
        # Save to Convex using unified service
        if existing_artifact_id:
            # PHASE 3: Use Unified Artifact Service for consistent update handling
            from app.services.unified_artifact_service import get_unified_artifact_service
            
            unified_service = get_unified_artifact_service()
            
            # Update artifact with edit_source tracking, version control, and conflict resolution
            update_result = await unified_service.update_artifact(
                artifact_id=existing_artifact_id,
                data=artifact_data_content,  # Use extracted data content
                data_model=artifact_dict.get("dataModel"),  # ✅ NEW: Pass dataModel through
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
            # Create new artifact using unified service
            from app.services.unified_artifact_service import get_unified_artifact_service
            from app.models.artifacts import ArtifactCreate, ArtifactMetadataCreate
            
            unified_service = get_unified_artifact_service()
            
            # Convert artifact_dict to ArtifactCreate model
            artifact_create = ArtifactCreate(
                type=artifact_dict["type"],
                title=artifact_dict.get("title"),
                data_model=artifact_dict.get("dataModel", {}),
                data=artifact_dict.get("data", {}),
                tags=artifact_dict.get("tags"),
                metadata=ArtifactMetadataCreate(
                    last_updated_by=widget_id,
                    edit_source="widget"
                ),
                project_id=project_id,
                widget_id=widget_id,
                user_id=user_id
            )
            
            create_response = await unified_service.create_artifact(
                artifact=artifact_create,
                edit_source="widget"
            )
            
            if not create_response.get("success"):
                logger.error(f"[SINGLE_ARTIFACT] Create failed: {create_response.get('error')}")
                return None
            
            # Extract artifact ID from response
            artifact_id = create_response.get("artifact_id")
            if artifact_id:
                artifact_dict["_id"] = artifact_id
                artifact_dict["artifact_id"] = artifact_id
            else:
                logger.error(f"[SINGLE_ARTIFACT] Create succeeded but no artifact_id returned")
                return None
        
        return artifact_dict
        
    except Exception as e:
        logger.error(f"[SINGLE_ARTIFACT] Error: {e}", exc_info=True)
        return None

