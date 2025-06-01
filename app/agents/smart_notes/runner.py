"""
Smart Note Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, and result storage for Smart Note analysis.
"""
import time
import json
from typing import Dict, Any, Optional
from app.agents.smart_notes.agent import smart_note_agent
from app.models.smart_note import SmartNotesResponse

async def run_smart_note_agent(content: str) -> Dict[str, Any]:
    """
    Stateless Smart Note agent runner: run the agent on provided note content only.
    All errors are caught and reported in the returned dictionary. No exceptions are propagated.
    """
    from app.models.smart_note import SmartNotesResponse
    import logging
    import traceback
    if not content:
        return {
            "success": False,
            "error": "Note content is empty; cannot analyze."
        }
    try:
        print(f"[runner] Passing note content to agent: {content[:100]}...")
        # Print the expected schema for Gemini
        print("[runner] SmartNotesResponse schema:")
        print(SmartNotesResponse.model_json_schema())
        # Print the prompt that will be sent to Gemini
        print(f"[runner] Agent prompt (truncated): {content[:500]}")
        try:
            raw_result = smart_note_agent.run(content, stream=False)
        except Exception as model_exc:
            print("[runner] Exception during Gemini agent run:")
            traceback.print_exc()
            return {
                "success": False,
                "error": f"Gemini agent invocation error: {str(model_exc)}",
                "trace": traceback.format_exc()
            }
        print(f"[runner] Raw agent output: {repr(raw_result)[:1000]}")
        # If output is RunResponse, extract .content
        if hasattr(raw_result, 'content'):
            agent_content = raw_result.content
        else:
            agent_content = raw_result
        # If agent_content is a Pydantic model, convert to dict
        if hasattr(agent_content, 'model_dump'):
            agent_content = agent_content.model_dump()
        # Filter out any extra fields before parsing, skip non-serializable types
        allowed_fields = set(SmartNotesResponse.model_fields.keys())
        filtered_result = {}
        if isinstance(agent_content, dict):
            for k, v in agent_content.items():
                if k in allowed_fields:
                    # Only include serializable values
                    try:
                        json.dumps(v)
                        filtered_result[k] = v
                    except Exception:
                        filtered_result[k] = str(v)
        print(f"[runner] Filtered agent output: {repr(filtered_result)[:1000]}")
        try:
            parsed = SmartNotesResponse(**filtered_result)
        except Exception as parse_error:
            print("[runner] Failed to parse agent output into SmartNotesResponse:")
            traceback.print_exc()
            # Fallback: if filtered_result is not serializable, return as string
            safe_filtered = filtered_result
            if not isinstance(filtered_result, dict):
                safe_filtered = str(filtered_result)
            return {
                "success": False,
                "error": f"Agent output did not match schema: {str(parse_error)}",
                "raw": str(raw_result),
                "filtered": safe_filtered,
                "trace": traceback.format_exc()
            }
        return {
            "success": True,
            "data": parsed.model_dump()
        }
    except Exception as agent_error:
        print("[runner] Agent error during execution:")
        traceback.print_exc()
        return {
            "success": False,
            "error": f"Agent error: {str(agent_error)}",
            "trace": traceback.format_exc()
        }
    