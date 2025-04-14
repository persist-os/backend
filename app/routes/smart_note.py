from fastapi import APIRouter, HTTPException
from typing import Dict, Any
from app.agents.smart_note_gemini import SmartNoteGemini

router = APIRouter(
    prefix="/api/smart-note",
    tags=["smart-note"],
    responses={404: {"description": "Not found"}},
)

@router.post("/analyze")
async def analyze_content(content_note: str) -> Dict[str, Any]:
    """
    Analyze content using the SmartNoteGemini agent.
    
    Args:
        content_note: The content creator's note to analyze
        
    Returns:
        Dict containing the structured analysis
        
    Raises:
        HTTPException: If there's an error in the analysis
    """
    try:
        analyzer = SmartNoteGemini()
        result = analyzer.analyze_content(content_note)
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

@router.post("/analyze/stream")
async def analyze_content_stream(content_note: str):
    """
    Stream the analysis of content using the SmartNoteGemini agent.
    
    Args:
        content_note: The content creator's note to analyze
        
    Returns:
        StreamingResponse with the analysis results
    """
    try:
        analyzer = SmartNoteGemini()
        return analyzer.analyze_content_stream(content_note)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error streaming content analysis: {str(e)}"
        ) 