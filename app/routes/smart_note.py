from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.agents.smart_note_gemini import SmartNoteGemini
from app.convex_toolkit.api.smart_note_convex import create_note
import asyncio

router = APIRouter(
    prefix="/smart-note",
    tags=["Smart Note"],
    responses={404: {"description": "Not found"}},
)

class SmartNoteRequest(BaseModel):
    userId: str = Field(..., description="User ID for the note owner")
    title: str = Field(..., description="Title of the note")
    content: str = Field(..., description="The content creator's note to save")
    important: Optional[bool] = Field(False, description="Is this note important?")
    type: Optional[str] = Field(None, description="Type of the note (ai_insight, conversation, idea, url, date, brainstorm)")
    tags: Optional[List[str]] = Field(default_factory=list, description="Tags for the note")
    references: Optional[List[dict]] = Field(default_factory=list, description="References for the note")

    model_config = {
        "json_schema_extra": {
            "required": ["userId", "title", "content"],
            "additionalProperties": False
        }
    }

@router.post("/save")
async def save_smart_note(request: SmartNoteRequest) -> Dict[str, Any]:
    """
    Save a SmartNote to Convex. Does not trigger analysis or fetch platform data.
    """
    try:
        note_response = await create_note(
            user_id=request.userId,
            title=request.title,
            content=request.content,
            important=request.important,
            type=request.type,
            tags=request.tags,
            references=request.references
        )
        if not note_response.get("success"):
            raise HTTPException(status_code=500, detail=note_response.get("error", "Failed to save note"))
        note_id = note_response.get("data", {}).get("_id") or note_response.get("data")
        return {
            "success": True,
            "noteId": note_id,
            "message": "Note saved successfully"
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error saving note: {str(e)}"
        )

@router.post("/analyze")
async def analyze_content(request: SmartNoteRequest) -> Dict[str, Any]:
    """
    Analyze content using the SmartNoteGemini agent.
    
    Args:
        request: The request containing the content note to analyze
        
    Returns:
        Dict containing the structured analysis
        
    Raises:
        HTTPException: If there's an error in the analysis
    """
    try:
        analyzer = SmartNoteGemini()
        result = analyzer.analyze_content(request.content_note)
        return {
            "success": True,
            "data": result,
            "message": "Content analyzed successfully"
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error analyzing content: {str(e)}"
        )