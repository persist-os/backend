from fastapi import APIRouter, HTTPException, Depends, Request, status
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_note_gemini import SmartNoteGemini
from app.convex_toolkit.api.smart_note_convex import create_note, get_note_by_id, get_notes_by_user, get_previous_analyses, get_analysis_by_note, update_note, delete_note
from app.utility.util_functions import load_prompt
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.auth.api_keys.validation_utility import validate_api_key_with_cache
import json
import html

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

class SmartNoteAnalyzeRequest(BaseModel):
    noteId: str = Field(..., description="ID of the note to analyze")
    platform: str = Field(..., description="Platform (e.g., 'web', 'instagram')")
    userId: Optional[str] = Field(None, description="User ID for personalization")
    templateInput: Optional[Dict[str, Any]] = Field(None, description="Optional template input")

    model_config = {
        "json_schema_extra": {
            "required": ["noteId", "platform"],
            "additionalProperties": False
        }
    }

security = HTTPBearer(auto_error=False)

async def verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Validates the API key from the HTTP Bearer token and returns associated key data.
    
    Raises:
        HTTPException: If the API key is missing or invalid, with status 401 Unauthorized.
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    api_key = credentials.credentials
    is_valid, key_data = await validate_api_key_with_cache(api_key)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return key_data

@router.post("/save", dependencies=[Depends(verify_api_key)])
async def save_smart_note(request: SmartNoteRequest) -> Dict[str, Any]:
    """
    Saves a new SmartNote to the Convex backend.
    
    Attempts to persist the provided SmartNote data and returns the note ID on success. Raises an HTTP 500 error if saving fails or if the note ID cannot be retrieved from the backend response.
    
    Args:
        request: The SmartNoteRequest containing note details to save.
    
    Returns:
        A dictionary with success status, the saved note's ID, and a confirmation message.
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
            raise HTTPException(status_code=500, detail=note_response.get("message", "Failed to save note"))
        # The actual noteId string is nested inside the 'data' dict returned by call_convex_api, under the key 'noteId'
        note_id_value = note_response.get("data", {}).get("noteId")
        if not note_id_value:
            # Fallback or error if noteId is not found where expected
            raise HTTPException(status_code=500, detail="Failed to retrieve noteId from Convex response")

        return {
            "success": True,
            "noteId": note_id_value,
            "message": "Note saved successfully"
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error saving note: {str(e)}"
        )

@router.post("/analyze")
async def analyze_content(request: SmartNoteAnalyzeRequest) -> Dict[str, Any]:
    """
    Constructs a prompt for content analysis using the SmartNoteGemini agent, incorporating previous analysis data for the specified note.
    
    Args:
        request: Contains the note ID, platform, and optional user and template input for analysis.
    
    Returns:
        A dictionary with a success flag, the constructed prompt, and a message indicating scaffold status.
    
    Raises:
        HTTPException: If analysis data is not found, has an invalid structure, or an internal error occurs.
    """
    try:
        # 1. Fetch the note analysis by noteId
        analysis_response = await get_analysis_by_note(request.noteId)
        if not analysis_response or not analysis_response.get("success"):
            raise HTTPException(status_code=404, detail="Analysis not found for the given noteId")
        analysis_data = analysis_response.get("data")

        # Validate analysis_data structure
        expected_keys = {"contentStrategy", "platformStrategy", "productionPlan", "growthStrategy", "recommendations", "metrics"}
        if not isinstance(analysis_data, dict) or not expected_keys.intersection(analysis_data.keys()):
            raise HTTPException(status_code=422, detail="Analysis data is missing required structure.")

        # Safely format analysis_data as a readable summary string
        try:
            analysis_str = json.dumps(analysis_data, indent=2, ensure_ascii=False)
        except Exception:
            analysis_str = str(analysis_data)

        # Sanitize/escape any user-provided content before including in the prompt
        safe_analysis_str = html.escape(analysis_str)

        # 2. Load prompt template and construct prompt
        instructions = load_prompt("smart_note_gemini/instructions")
        description = load_prompt("smart_note_gemini/description")

        prompt = f"""
{instructions}

{description}

Analysis Data (sanitized):
{safe_analysis_str}
"""

        # 3. (Scaffold) Call Gemini agent (to be implemented)
        result = {"prompt": prompt}

        return {
            "success": True,
            "data": result,
            "message": "Prompt constructed successfully (scaffold)"
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error analyzing content: {str(e)}"
        )

@router.get("/{note_id}", dependencies=[Depends(verify_api_key)])
async def get_smart_note(note_id: str, key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    """
    Retrieves a SmartNote by its note ID for the authenticated user.
    
    Raises:
        HTTPException: If the user ID is missing from the API key, if the note is not found, or if the response structure is invalid.
    
    Returns:
        A dictionary containing the success status and the SmartNote data.
    """
    user_id = key_data.get("user_id")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")

    convex_response = await get_note_by_id(note_id, user_id=user_id)
    
    if not convex_response.get("success"):
        # If the call to Convex itself failed (e.g., network issue, or Convex returned success:false)
        raise HTTPException(status_code=404, detail=convex_response.get("message", "Failed to fetch note from Convex"))
    
    # The actual note object from Convex is nested under the "note" key in its successful response data
    # and call_convex_api wraps this in another "data" key.
    # So, convex_response.get("data") is {"success": true, "note": {...}}
    actual_note_data = convex_response.get("data", {}).get("note")
    
    if actual_note_data is None:
        # This case means Convex call was "successful" but didn't return a note object where expected
        # This could happen if the Convex endpoint successfully processed the request but found no note (e.g. returns {"success":true, "note":null})
        # or if the structure is different than expected.
        raise HTTPException(status_code=404, detail="Note data not found in Convex response or structure mismatch")

    return {"success": True, "data": actual_note_data}

@router.get("/user/{user_id}", dependencies=[Depends(verify_api_key)])
async def get_smart_notes_by_user(user_id: str) -> Dict[str, Any]:
    """
    Retrieves all SmartNotes associated with the specified user.
    
    Args:
        user_id: The unique identifier of the user whose notes are to be fetched.
    
    Returns:
        A dictionary containing a success flag and a list of the user's SmartNotes.
    
    Raises:
        HTTPException: If the notes cannot be found or the response structure is invalid.
    """
    convex_response = await get_notes_by_user(user_id)
    if not convex_response.get("success"):
        raise HTTPException(status_code=404, detail=convex_response.get("message", "Notes not found for user"))
    
    # The actual list of notes from Convex is nested under the "notes" key
    # in its successful response data, which call_convex_api wraps in another "data" key.
    # So, convex_response.get("data") is {"success": true, "notes": [...]}
    actual_notes_list = convex_response.get("data", {}).get("notes")

    if actual_notes_list is None:
        # This case means Convex call was "successful" but didn't return a list of notes where expected.
        # It could be an empty list (which is fine) or a different structure.
        # If an empty list is valid, this check might need to be just for None if an empty list is an error.
        # For now, assume None means an issue, but an empty list is a valid "no notes found" scenario.
        raise HTTPException(status_code=404, detail="Notes data not found in Convex response or structure mismatch")

    return {"success": True, "data": actual_notes_list}

@router.put("/{note_id}", dependencies=[Depends(verify_api_key)])
@router.patch("/{note_id}", dependencies=[Depends(verify_api_key)])
async def update_smart_note(note_id: str, update_fields: Dict[str, Any], key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    """
    Updates fields of a SmartNote identified by note_id for the authorized user.
    
    Args:
        note_id: The unique identifier of the SmartNote to update.
        update_fields: A dictionary of fields and values to update in the note.
    
    Returns:
        A dictionary containing the update status, updated note data, and a success message.
    
    Raises:
        HTTPException: If the user ID is missing from the API key or the update operation fails.
    """
    user_id = key_data.get("user_id")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")

    # The update_fields from the request body is directly used as the "updates" part of the Convex request
    update_response = await update_note(note_id, user_id=user_id, update_fields=update_fields)
    
    if not update_response.get("success"):
        raise HTTPException(status_code=400, detail=update_response.get("message", "Failed to update note"))
    
    # Assuming the Convex PATCH /api/notes/:noteId endpoint returns the updated note object
    # (or a success indicator) in update_response.get("data")
    return {"success": True, "data": update_response.get("data"), "message": "Note updated successfully"}

@router.delete("/{note_id}", dependencies=[Depends(verify_api_key)])
async def delete_smart_note(note_id: str, key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    """
    Deletes a SmartNote identified by note_id for the authorized user.
    
    Raises:
        HTTPException: If the user ID is missing from the API key or if the deletion fails.
    
    Returns:
        A dictionary indicating successful deletion and related data.
    """
    user_id = key_data.get("user_id")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")

    delete_response = await delete_note(note_id, user_id=user_id)
    
    if not delete_response.get("success"):
        raise HTTPException(status_code=400, detail=delete_response.get("message", "Failed to delete note"))
    
    # Assuming the Convex DELETE /api/notes/:noteId endpoint returns a success indicator
    # e.g., {"success": true, "data": {"deletedCount": 1}} or similar
    return {"success": True, "message": "Note deleted successfully", "data": delete_response.get("data")}