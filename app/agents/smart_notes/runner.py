"""
Smart Note Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, and result storage for Smart Note analysis.
"""
import time
import json
from typing import Dict, Any
from app.agents.smart_notes.agent import smart_note_agent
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
        # Note: Analysis storage functionality is not available via current API endpoints
        return {
            "success": True,
            "data": analysis_result,
            "message": "Analysis completed successfully. Note: Storage functionality is not available."
        }
    except Exception as agent_error:
        return {"error": f"Agent execution/parsing failed: {str(agent_error)}"}
        