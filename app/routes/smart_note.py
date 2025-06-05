from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_notes.runner import run_smart_note_agent

import logging
logger = logging.getLogger("smart_note")

class SmartNoteAnalyzeRequest(BaseModel):
    noteId: str = Field(..., description="ID of the note to analyze")
    platform: str = Field(..., description="Platform (e.g., 'web', 'instagram')")
    templateInput: Optional[Dict[str, Any]] = Field(None, description="Optional template input")

    model_config = {
        "json_schema_extra": {
            "required": ["noteId", "platform"],
            "additionalProperties": False
        }
    }

class SmartNoteAnalyzeInput(BaseModel):
    content: str

router = APIRouter(
    prefix="/smart-note",
    tags=["Smart Notes"],
    responses={404: {"description": "Not found"}},
)

from fastapi import Body

def summarize_analyses(analyses):
    summaries = []
    for i, analysis in enumerate(analyses):
        output = analysis.get("output", {})
        platform = analysis.get("platform", "unknown")
        content_type = output.get("contentStrategy", {}).get("overview", {}).get("contentType", "N/A")
        core_idea = output.get("contentStrategy", {}).get("overview", {}).get("coreIdea", "N/A")
        summary = f"{i+1}. Platform: {platform}, Type: {content_type}, Idea: {core_idea}"
        summaries.append(summary)
    return "\n".join(summaries) if summaries else "No previous analyses found."

@router.post("/analyze")
async def analyze_content(request: Request, body: SmartNoteAnalyzeInput) -> Dict[str, Any]:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    note = {"content": body.content}
    agent_result = await run_smart_note_agent(note, user_id)
    return agent_result
