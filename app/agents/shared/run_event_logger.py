import logging
import asyncio
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from agno.agent import Agent
from agno.run.agent import RunOutput, RunOutputEvent

from app.models.agno_run_event_model import AgnoRunEvent
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)

# ✅ CONCURRENCY CONTROL: Limit concurrent usage logging to prevent resource exhaustion
_usage_logging_semaphore = asyncio.Semaphore(20)  # Max 20 concurrent usage logs
_event_persistence_semaphore = asyncio.Semaphore(10)  # Max 10 concurrent event batches

DEFAULT_CAPTURE_EVENTS = {
    "RunStarted",
    "RunCompleted",
    "RunError",
    "RunCancelled",
    "ToolCallStarted",
    "ToolCallCompleted",
    "ReasoningStarted",
    "ReasoningStep",
    "ReasoningCompleted",
    "ParserModelResponseStarted",
    "ParserModelResponseCompleted",
    "OutputModelResponseStarted",
    "OutputModelResponseCompleted",
}


def run_agent_with_events(
    agent: Agent,
    *,
    telemetry_context: Optional[Dict[str, Any]] = None,
    capture_event_types: Optional[Iterable[str]] = None,
    capture_content: bool = True,
    **run_kwargs: Any,
) -> Tuple[RunOutput, List[AgnoRunEvent]]:
    """
    Execute an agent with streaming enabled, capture key run events, and return the final RunOutput.
    """

    events: List[AgnoRunEvent] = []
    content_fragments: List[str] = []
    stream_kwargs = dict(run_kwargs)

    if "input" not in stream_kwargs:
        for alias in ("prompt", "input_text", "text"):
            if alias in stream_kwargs:
                stream_kwargs["input"] = stream_kwargs.pop(alias)
                break
    if "input" not in stream_kwargs:
        raise TypeError("Agent run requires an 'input' argument")

    stream_kwargs.update({"stream": True, "yield_run_response": True})
    stream_result = agent.run(**stream_kwargs)

    whitelist = set(capture_event_types) if capture_event_types else DEFAULT_CAPTURE_EVENTS
    base_context = {
        "agentId": getattr(agent, "id", None),
        "agentName": getattr(agent, "name", None),
        "agentType": getattr(agent, "role", None),
    }
    if telemetry_context:
        base_context.update({k: v for k, v in telemetry_context.items() if v is not None})

    final_output: Optional[RunOutput] = None

    if isinstance(stream_result, RunOutput):
        final_output = stream_result
    else:
        for chunk in stream_result:
            if isinstance(chunk, RunOutput):
                final_output = chunk
                continue

            if not (isinstance(chunk, RunOutputEvent) or is_dataclass(chunk)):
                logger.debug("Skipping unknown streaming chunk: %s", type(chunk))
                continue

            payload = asdict(chunk)
            event_type = payload.get("event") or payload.get("eventType") or "UnknownEvent"

            if event_type == "RunContent":
                if capture_content:
                    content_value = payload.get("content")
                    text_value = ""
                    if isinstance(content_value, str):
                        text_value = content_value.strip()
                    elif isinstance(content_value, dict):
                        text_value = str(content_value.get("content", "")).strip()
                    if text_value:
                        content_fragments.append(text_value)
                continue

            if whitelist and event_type not in whitelist:
                continue

            processed_payload = _normalise_event_payload(payload, event_type, base_context)
            _append_event_if_valid(events, processed_payload)

    if final_output is None:
        raise RuntimeError("Agent run did not yield a RunOutput result.")

    if capture_content:
        final_content = ""
        if hasattr(final_output, "content") and final_output.content:
            final_content = str(final_output.content).strip()
        elif content_fragments:
            final_content = "\n".join(content_fragments).strip()

        if final_content:
            # 🔮 ORACLE PHASE 4: Add createdAt for CONVEX_SAVE_ABSOLUTE_LAW compliance
            import time
            final_event_payload = {
                "eventType": "FinalContent",
                "event": {"content": final_content},
                "runId": getattr(final_output, "run_id", None),
                "createdAt": int(time.time() * 1000),  # ✅ REQUIRED by Convex validator
                **base_context,
                "userId": base_context.get("userId"),
                "sessionId": base_context.get("sessionId"),
            }
            _append_event_if_valid(events, final_event_payload)

    # 🔮 ORACLE PHASE 2: Usage tracking moved to agent_factory.run_agent() entry point
    # This function no longer tracks usage - tracking happens once at factory level

    # 🔮 ORACLE PHASE 5: Log tool calls for analytics
    _log_tool_calls_async(final_output, telemetry_context)

    # 🔮 ORACLE PHASE 4: Persist events to Convex agnoRunEvents table
    if events:
        _persist_events_async(events)

    logger.debug("Collected %d Agno events for agent run", len(events))
    return final_output, events


def _normalise_event_payload(
    raw_payload: Dict[str, Any],
    event_type: str,
    base_context: Dict[str, Any],
) -> Dict[str, Any]:
    """Map Agno event dataclass fields onto our storage schema."""

    payload = dict(raw_payload)
    field_mapping = {
        "created_at": "createdAt",
        "agent_id": "agentId",
        "agent_name": "agentName",
        "run_id": "runId",
        "parent_run_id": "parentRunId",
        "session_id": "sessionId",
        "workflow_id": "workflowId",
        "workflow_run_id": "workflowRunId",
        "step_id": "stepId",
        "step_name": "stepName",
        "step_index": "stepIndex",
    }

    for source, target in field_mapping.items():
        if source in payload:
            payload[target] = payload.pop(source)

    payload["eventType"] = event_type
    
    # 🔮 ORACLE PHASE 4: Ensure createdAt is ALWAYS present (LAW #3 compliance)
    # Convex requires createdAt as v.float64() - if missing, add current timestamp
    if "createdAt" not in payload:
        import time
        payload["createdAt"] = int(time.time() * 1000)  # Unix timestamp in milliseconds

    base_keys = {
        "runId",
        "agentId",
        "agentType",
        "agentName",
        "userId",
        "sessionId",
        "eventType",
        "createdAt",
        "customType",
        "telemetryContext",
        "metadata",
    }

    extra_fields: Dict[str, Any] = {}
    for key in list(payload.keys()):
        if key not in base_keys:
            extra_fields[key] = payload.pop(key)

    if extra_fields:
        payload["event"] = extra_fields

    for ctx_key, ctx_value in base_context.items():
        if ctx_value is not None:
            payload.setdefault(ctx_key, ctx_value)

    if base_context:
        payload.setdefault("telemetryContext", base_context)

    return payload


def _append_event_if_valid(events: List[AgnoRunEvent], payload: Dict[str, Any]) -> None:
    """Validate payload via Pydantic before appending to the collected events."""
    try:
        events.append(AgnoRunEvent.model_validate(payload))
    except Exception as exc:
        logger.warning("Failed to serialise Agno event %s: %s", payload.get("eventType"), exc, exc_info=True)


async def _log_usage_blocking(run_output: RunOutput, telemetry_context: Optional[Dict[str, Any]]) -> None:
    """
    Log LLM usage SYNCHRONOUSLY (waits for completion).
    
    🚨 EMERGENCY FIX: Fire-and-forget was causing task storms (70K+ logs per message).
    This version WAITS for logging to complete, ensuring exactly one log per agent run.
    
    Trade-off: Adds ~50-100ms latency but guarantees correctness.
    """
    from app.utils.runoutput_utils import extract_metrics_from_runoutput
    from app.services.usage_logger import log_agent_usage
    
    # Extract metrics
    metrics = extract_metrics_from_runoutput(run_output)
    if not metrics:
        return
    
    # Extract required context
    if not telemetry_context:
        return
    
    user_id = telemetry_context.get("userId")
    agent_type = telemetry_context.get("agentType")
    if not user_id or not agent_type:
        return
    
    # Extract model info + run_id for dedup
    provider = getattr(run_output, "model_provider", "unknown")
    model_id = getattr(run_output, "model", "unknown")
    run_id = getattr(run_output, "run_id", None)  # ← CRITICAL for dedup
    session_id = telemetry_context.get("sessionId")
    project_id = telemetry_context.get("projectId")
    
    # ✅ WAIT for logging to complete (blocking but correct)
    try:
        async with _usage_logging_semaphore:
            await log_agent_usage(
                user_id=user_id,
                agent_type=agent_type,
                metrics=metrics,
                provider=provider,
                model_id=model_id,
                session_id=session_id,
                project_id=project_id,
                run_id=run_id,  # ← Pass run_id for stable dedup
            )
        logger.info(f"[ORACLE] ✅ Usage logged (blocking): {sanitize_user_id_for_log(user_id)}/{agent_type}/{run_id}")
    except Exception as e:
        logger.error(f"[ORACLE] ❌ Usage logging failed: {e}", exc_info=True)


def _log_tool_calls_async(run_output: RunOutput, telemetry_context: Optional[Dict[str, Any]]) -> None:
    """
    Log tool calls from agent run to Convex for analytics.
    
    🔮 ORACLE PHASE 5: Non-blocking tool call tracking called after every agent run.
    
    Pattern: LAW IV (ATOMICITY) - Fire-and-forget async using asyncio.create_task
    Integration: Centralized hook in run_event_logger.py (all agents tracked automatically)
    Service: Uses tool_call_tracker.py (replicated from context_usage_tracker.py pattern)
    
    This function extracts tool calls and schedules tracking without blocking the agent response.
    Non-blocking ensures zero performance impact on agent execution.
    """
    import asyncio
    from app.services.tool_call_tracker import tool_call_tracker
    
    # Extract tool calls from RunOutput
    # CRITICAL: Check both run_output.tool_calls (direct) and run_output.messages (agno v2.0 pattern)
    tool_calls_to_track = []
    
    # Check 1: Direct tool_calls attribute (agno v2.1+)
    if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
        tool_calls_to_track = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
    
    # Check 2: Tool calls in messages (agno v2.0 pattern - from example code)
    elif hasattr(run_output, 'messages') and run_output.messages:
        for msg in run_output.messages:
            if hasattr(msg, 'tool_calls') and msg.tool_calls:
                tool_calls_to_track.extend(msg.tool_calls)
    
    if not tool_calls_to_track:
        logger.debug("[ORACLE] No tools called in this run (checked both run_output.tool_calls and run_output.messages)")
        return
    
    # Use the extracted tool_calls list
    tool_calls = tool_calls_to_track
    
    # Extract required context
    if not telemetry_context:
        logger.debug("[ORACLE] No telemetry context for tool call tracking")
        return
    
    user_id = telemetry_context.get("userId")
    agent_type = telemetry_context.get("agentType")
    
    if not user_id or not agent_type:
        user_hash = sanitize_user_id_for_log(user_id) if user_id else "none"
        logger.debug(f"[ORACLE] Missing user_id or agent_type for tool tracking: {user_hash}/{agent_type}")
        return
    
    # Extract run and session info
    run_id = getattr(run_output, "run_id", "unknown")
    session_id = telemetry_context.get("sessionId") or telemetry_context.get("projectId") or "unknown"
    
    # Schedule tracking task (fire-and-forget, non-blocking)
    try:
        from app.utility.async_task_manager import safe_create_task
        safe_create_task(
            tool_call_tracker.track_tool_calls(
                user_id=user_id,
                agent_type=agent_type,
                run_id=run_id,
                session_id=session_id,
                tool_calls=run_output.tool_calls,
            ),
            task_name="tool_call_tracking",
            logger_instance=logger
        )
        logger.debug(f"[ORACLE] Scheduled tool call tracking: {len(run_output.tool_calls)} tools | {agent_type}")
    except Exception as e:
        # Non-blocking: Don't fail if tracking can't be scheduled
        logger.warning(f"[ORACLE] Failed to schedule tool call tracking: {e}")


def _persist_events_async(events: List[AgnoRunEvent]) -> None:
    """
    Persist AgnoRunEvents to Convex agnoRunEvents table.
    
    🔮 ORACLE PHASE 4: Non-blocking event persistence for telemetry.
    ✅ CONCURRENCY CONTROL: Uses semaphore to prevent resource exhaustion.
    
    This function schedules event persistence without blocking the agent response.
    """
    from app.convex_toolkit.api.agno_run_events_convex import record_agno_run_events
    
    if not events:
        return
    
    # ✅ Schedule persistence task with semaphore limit
    async def _persist_with_semaphore():
        """Inner async function to handle semaphore-controlled persistence."""
        async with _event_persistence_semaphore:
            try:
                await record_agno_run_events(events)
                logger.debug(f"[ORACLE] ✅ Persisted {len(events)} AgnoRunEvents")
            except Exception as e:
                logger.warning(f"[ORACLE] ❌ Event persistence failed: {e}")
    
    try:
        from app.utility.async_task_manager import safe_create_task
        safe_create_task(
            _persist_with_semaphore(),
            task_name="event_persistence",
            logger_instance=logger
        )
        logger.debug(f"[ORACLE] 📝 Scheduled persistence of {len(events)} AgnoRunEvents")
    except Exception as e:
        # Non-blocking: Don't fail if persistence can't be scheduled
        logger.warning(f"[ORACLE] Failed to schedule event persistence: {e}")
