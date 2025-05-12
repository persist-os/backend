"""
Smart Note Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, and result storage for Smart Note analysis.
"""
import time
import json
from typing import Dict, Any
from app.agents.smart_notes.agent import smart_note_agent
from app.convex_toolkit.api.smart_note_convex import store_smart_note
from app.models.smart_note import SmartNoteResponse

def run_smart_note_agent(user_id: str, smart_note_id: str) -> Dict[str, Any]:
    """
    Runs the complete Smart Note agent analysis pipeline for a given user and smart note.

    Args:
        user_id (str): The user requesting the analysis.
        smart_note_id (str): The ID of the smart note to analyze.

    Returns:
        Dict[str, Any]:
            - On success: The structured analysis result as a dictionary.
            - On failure: A dictionary with error details and context.

    All errors are caught and reported in the returned dictionary. No exceptions are propagated.
    """
    start_time = time.time()
    try:
        analysis_result = smart_note_agent.run(smart_note_id, stream=False)
    except Exception as agent_error:
        return {"error": f"Agent execution/parsing failed: {str(agent_error)}"}
        