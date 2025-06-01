from fastapi import APIRouter, HTTPException, Depends, Request, status
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_note_gemini import SmartNoteGemini
from app.convex_toolkit.api.smart_note_convex import create_note, get_note_by_id, get_notes_by_user, get_previous_analyses, get_analysis_by_note, update_note, delete_note, create_analysis, update_note_with_analysis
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

@router.post("/analyze", dependencies=[Depends(verify_api_key)])
async def analyze_content(request: SmartNoteAnalyzeRequest, key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    """
    Analyze content using the SmartNoteGemini agent, then store and link the analysis.
    Now uses previous analyses to generate new, non-repetitive, platform-specific ideas.
    """
    # user_id_from_key = key_data.get("user_id") # Available if needed for logging or personalized prompts

    # 1. Fetch the original note's content to provide context to the agent.
    original_note_response = await get_note_by_id(request.noteId, user_id=request.userId or key_data.get("user_id"))
    if not original_note_response.get("success") or not original_note_response.get("data"):
        raise HTTPException(status_code=404, detail=f"Original note with ID '{request.noteId}' not found or not accessible.")
    
    original_note_content = original_note_response.get("data", {}).get("content")
    original_note_type = original_note_response.get("data", {}).get("type", "unknown")
    if not original_note_content:
        raise HTTPException(status_code=404, detail=f"Content for note ID '{request.noteId}' is empty or could not be fetched.")

    # 2. Fetch previous analyses for this user and platform (limit 5)
    previous_analyses = await get_previous_analyses(
        user_id=request.userId or key_data.get("user_id"),
        platform=request.platform,
        limit=5
    )
    previous_analyses_summary = summarize_analyses(previous_analyses)

    # 3. Build the LLM prompt
    prompt = f"""
You are a content strategist. The user has previously created content on {request.platform}.
Here are summaries of their last 5 analyses for this platform:
{previous_analyses_summary}

Given their history, suggest 3 new content ideas for {request.platform} that are different from what they've done before. 
Make sure each idea is actionable, platform-specific, and leverages trends or gaps in their past content.

Current Note: {original_note_content}
"""

    smart_note_agent = SmartNoteGemini()

    try:
        # 4. Call the Gemini agent to get the analysis text
        analysis_text_response = await smart_note_agent.analyze_note_content({"prompt": prompt})
        if not analysis_text_response:
            raise HTTPException(status_code=500, detail="Analysis generation failed or returned empty content.")
        try:
            analysis_output_dict = json.loads(analysis_text_response)
        except json.JSONDecodeError:
            print(f"Failed to parse Gemini analysis text as JSON. Raw text: {analysis_text_response[:500]}...")
            raise HTTPException(status_code=500, detail="Failed to parse analysis response from Gemini.")

        # 5. Store the new analysis in Convex
        new_analysis_convex_response = await create_analysis(
            note_id=request.noteId,
            platform=request.platform,
            output=analysis_output_dict
        )
        if not new_analysis_convex_response.get("success"):
            raise HTTPException(status_code=500, detail=f"Failed to store new analysis: {new_analysis_convex_response.get('message')}")
        new_analysis_id = new_analysis_convex_response.get("data", {}).get("analysisId")
        if not new_analysis_id:
            new_analysis_id = new_analysis_convex_response.get("data", {}).get("_id")
        if not new_analysis_id:
            raise HTTPException(status_code=500, detail="Failed to retrieve new analysis ID after storage.")
        link_response = await update_note_with_analysis(note_id=request.noteId, analysis_id=new_analysis_id)
        if not link_response.get("success"):
            print(f"Warning: Failed to link analysis ID {new_analysis_id} to note {request.noteId}: {link_response.get('message')}")
        return {
            "success": True,
            "analysisId": new_analysis_id,
            "data": analysis_output_dict,
            "message": "Content analyzed and saved successfully."
        }
    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        print(f"Unexpected error during content analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=f"An unexpected error occurred during analysis: {str(e)}")

@router.get("/{note_id}", dependencies=[Depends(verify_api_key)])
async def get_smart_note(note_id: str, key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    """
    Fetch a SmartNote by its noteId.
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
    Fetch all SmartNotes for a given user.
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
    Update a SmartNote by noteId. Accepts a dict of fields to update.
    Requires userId for authorization, obtained from API key.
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
    Delete a SmartNote by noteId.
    Requires userId for authorization, obtained from API key.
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

@router.post("/generate-prompts", dependencies=[Depends(verify_api_key)])
async def generate_prompts(request: Request, key_data: Dict[str, Any] = Depends(verify_api_key)):
    body = await request.json()
    note_id = body.get("noteId")
    user_id = body.get("userId") or key_data.get("user_id")
    platform = body.get("platform")
    if not note_id or not user_id:
        raise HTTPException(status_code=400, detail="Missing noteId or userId in request body")
    # Fetch the note content
    note_response = await get_note_by_id(note_id, user_id)
    if not note_response.get("success") or not note_response.get("data"):
        raise HTTPException(status_code=404, detail="Note not found or not accessible")
    note_content = note_response.get("data", {}).get("content")
    note_type = note_response.get("data", {}).get("type", "unknown")
    content_category = note_response.get("data", {}).get("platform", platform or "unknown")
    if not note_content:
        raise HTTPException(status_code=404, detail="Note content is empty or missing")
    # Use SmartNoteGemini to generate prompts
    agent = SmartNoteGemini()
    # Prepare the request for the agent
    agent_request = agent.SmartNoteRequest(
        content_note=note_content,
        note_type=note_type,
        content_category=content_category
    )
    ai_response = await agent.analyze_note_content(agent_request)
    if not ai_response:
        raise HTTPException(status_code=500, detail="AI did not return any prompts")
    # Try to parse the response as a list of prompts
    try:
        # If the AI returns a JSON list, parse it
        prompts = json.loads(ai_response)
        if isinstance(prompts, dict) and "prompts" in prompts:
            prompts = prompts["prompts"]
        if not isinstance(prompts, list):
            prompts = [str(prompts)]
    except Exception:
        # Fallback: split by newlines if not JSON
        prompts = [line.strip() for line in ai_response.split("\n") if line.strip()]
    return {"prompts": prompts}