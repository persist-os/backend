from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional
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
    content: str = Field(..., description="The note content")
    platform: str = Field(..., description="Platform (e.g., 'web', 'instagram')")
    createdAt: int = Field(..., description="Timestamp in ms since epoch")
    type: Optional[str] = Field(None, description="Type of the note (e.g., 'brainstorm')")
    templateInput: Optional[Dict[str, Any]] = Field(None, description="Optional template input")
    analysisId: Optional[str] = Field(None, description="Optional analysis ID")

    model_config = {
        "json_schema_extra": {
            "required": ["userId", "content", "platform", "createdAt"],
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
            content=request.content,
            platform=request.platform,
            created_at=request.createdAt,
            type=request.type,
            template_input=request.templateInput,
            analysis_id=request.analysisId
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