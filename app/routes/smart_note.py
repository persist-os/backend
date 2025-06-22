from fastapi import APIRouter, HTTPException, Request, status, Depends, Body
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_notes.runner import run_smart_note_agent
from app.agents.smart_notes.title_type_analyzer.agent import title_type_analyzer
from app.models.smart_note import (
    SmartNoteRequest, 
    TitleTypeAnalysisRequest,
    TitleTypeAnalysisResponse
)
from app.convex_toolkit.api.smart_note_convex import update_note, get_note_by_id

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

@router.post("/analyze-title-type", response_model=TitleTypeAnalysisResponse)
async def analyze_title_and_type(
    request: Request,
    body: TitleTypeAnalysisRequest = Body(...)
):
    """
    🎯 UNIFIED ENDPOINT: Generate both title and type classification in one call.
    Saves directly to backend - no frontend Convex calls needed.
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state")
    
    # Validate content
    if not body.content or len(body.content.strip()) < 5:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Content too short for analysis")
    
    try:
        # Use unified agent to get both title and type
        result = title_type_analyzer.analyze_content(
            content=body.content,
            platform=body.platform or "general"
        )
        
        # Extract results
        title = result.get("title", "Smart Note")
        note_type = result.get("type", "idea_bank")
        confidence = result.get("confidence", 60)
        reasoning = result.get("reasoning", "AI analysis completed")
        
        # Save to backend if noteId provided
        if body.noteId:
            updates = {
                "title": title,
                "type": note_type,
                "titleGenerated": True,
                "typeGenerated": True
            }
            
            update_result = await update_note(body.noteId, updates, user_id)
            if not update_result.get("success"):
                logger.warning(f"Failed to save title/type to note {body.noteId}: {update_result.get('error')}")
        
        return TitleTypeAnalysisResponse(
            success=True,
            title=title,
            type=note_type,
            confidence=confidence,
            reasoning=reasoning,
            message="Title and type generated successfully",
            titleGenerated=True,
            typeGenerated=True
        )
        
    except Exception as e:
        logger.error(f"Title/type analysis error: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
