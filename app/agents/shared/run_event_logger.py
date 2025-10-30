import logging
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from agno.agent import Agent
from agno.run.agent import RunOutput, RunOutputEvent

from app.models.agno_run_event_model import AgnoRunEvent

logger = logging.getLogger(__name__)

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
            final_event_payload = {
                "eventType": "FinalContent",
                "event": {"content": final_content},
                "runId": getattr(final_output, "run_id", None),
                **base_context,
                "userId": base_context.get("userId"),
                "sessionId": base_context.get("sessionId"),
            }
            _append_event_if_valid(events, final_event_payload)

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
