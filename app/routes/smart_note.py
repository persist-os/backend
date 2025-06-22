from fastapi import APIRouter, HTTPException, Request, status, Depends
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_notes.runner import run_smart_note_agent
from app.agents.smart_notes.title_generator.agent import title_agent
from app.models.smart_note import SmartNoteRequest
from app.convex_toolkit.api.smart_note_convex import update_note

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

def get_user_id(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    return user_id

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

@router.post("/generate-title")
async def generate_note_title(
    request: SmartNoteRequest,
    user_id: str = Depends(get_user_id)  # Your auth dependency
):
    """
    Generate a title for note content using AI.
    """
    try:
        if not request.content or len(request.content.strip()) < 10:
            raise HTTPException(status_code=400, detail="Content too short for title generation")
        
        # Generate title using the agent
        title = title_agent.generate_title(
            content=request.content,
            platform=request.platform or "general"
        )
        
        # Update the note if noteId is provided
        if request.noteId:
            await update_note(request.noteId, {"title": title}, user_id)
        
        return {
            "success": True,
            "title": title,
            "message": "Title generated successfully"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Title generation failed: {str(e)}")

@router.post("/save-with-title")
async def save_note_with_generated_title(
    request: SmartNoteRequest,
    user_id: str = Depends(get_user_id)
):
    """
    Save a note and automatically generate title if needed.
    """
    try:
        # Check if title generation is needed
        needs_title = (
            not request.title or 
            request.title.strip() == "" or 
            request.title == "Untitled Note"
        )
        
        if needs_title and request.content and len(request.content.strip()) >= 10:
            # Generate title
            generated_title = title_agent.generate_title(
                content=request.content,
                platform=request.platform or "general"
            )
            request.title = generated_title
        
        # Save the note (integrate with your existing save logic)
        note_id = await save_note_to_convex(request, user_id)
        
        return {
            "success": True,
            "noteId": note_id,
            "title": request.title,
            "titleGenerated": needs_title,
            "message": "Note saved successfully"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Save failed: {str(e)}")
