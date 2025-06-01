from fastapi import APIRouter, HTTPException, Depends, Request, status
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_notes.runner import run_smart_note_agent
from app.convex_toolkit.api.smart_note_convex import (
    get_note_by_id, get_notes_by_user, get_analyses_by_note, 
    update_note, delete_note, create_analysis, update_note_with_analysis, 
    get_previous_analyses
)
from app.utility.util_functions import load_prompt

import json
import html

router = APIRouter(
    prefix="/smart-note",
    tags=["Smart Note"],
    responses={404: {"description": "Not found"}},
)

from fastapi import Body

@router.post("/save")
async def save_smart_note(request: Request, body: dict = Body(...)) -> Dict[str, Any]:
    """
    Create a new smart note. Requires content and platform. Returns the created note.
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")
    content = body.get("content")
    platform = body.get("platform")
    if not content or not platform:
        raise HTTPException(status_code=400, detail="Both 'content' and 'platform' fields are required.")
    # Compose payload for Convex
    payload = {
        "content": content,
        "platform": platform,
        "type": body.get("type"),
        "templateInput": body.get("templateInput"),
        "analysisId": body.get("analysisId"),
        "userId": user_id
    }
    # Remove None values
    payload = {k: v for k, v in payload.items() if v is not None}
    print(f"[save_smart_note] Incoming payload: {json.dumps(payload)[:500]}")
    from app.convex_toolkit.api.smart_note_convex import create_note
    result = await create_note(payload)
    print(f"[save_smart_note] Convex response: {json.dumps(result)[:500]}")
    note_data = result.get("data")
    note_id = None
    # Extract note_id from nested structure if present
    if note_data:
        if isinstance(note_data, dict) and "note" in note_data and isinstance(note_data["note"], dict):
            note_id = note_data["note"].get("_id") or note_data["note"].get("id")
        else:
            note_id = note_data.get("_id") or note_data.get("id")
    if not result.get("success"):
        print(f"[save_smart_note] ERROR: Convex create_note failed: {result.get('message')}")
        raise HTTPException(status_code=400, detail=result.get("message", "Failed to create note"))
    if not note_id:
        print(f"[save_smart_note] WARNING: Note created but no note_id found in response data: {json.dumps(note_data)[:500]}")
    else:
        print(f"[save_smart_note] Note created with note_id: {note_id}")
    # Return the note object itself as 'data' for frontend compatibility
    note_obj = note_data["note"] if isinstance(note_data, dict) and "note" in note_data else note_data
    return {"success": True, "data": note_obj, "noteId": note_id, "message": "Note created successfully"}


class SmartNoteRequest(BaseModel):
    content: str = Field(..., description="The note content")
    platform: str = Field(..., description="Platform (e.g., 'web', 'instagram')")
    type: Optional[str] = Field(None, description="Type of the note (e.g., 'brainstorm')")
    templateInput: Optional[Dict[str, Any]] = Field(None, description="Optional template input")
    analysisId: Optional[str] = Field(None, description="Optional analysis ID")

    model_config = {
        "json_schema_extra": {
            "required": ["content", "platform"],
            "additionalProperties": False
        }
    }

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
async def analyze_content(request: Request) -> Dict[str, Any]:
    body = await request.json()
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    content = body.get("content")
    if not content:
        raise HTTPException(status_code=400, detail="'content' is required for analysis.")
    agent_result = await run_smart_note_agent(content)
    return agent_result

@router.get("/{note_id}")
async def get_smart_note(request: Request, note_id: str) -> Dict[str, Any]:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")
    convex_response = await get_note_by_id(note_id, user_id=user_id)
    if not convex_response.get("success"):
        raise HTTPException(status_code=404, detail=convex_response.get("message", "Failed to fetch note from Convex"))
    actual_note_data = convex_response.get("data", {}).get("note")
    if actual_note_data is None:
        raise HTTPException(status_code=404, detail="Note data not found in Convex response or structure mismatch")
    return {"success": True, "data": actual_note_data}

@router.get("/user")
async def get_my_notes(request: Request) -> Dict[str, Any]:
    """
    Fetch all SmartNotes for the authenticated user (user_id from API key).
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")
    convex_response = await get_notes_by_user(user_id)
    if not convex_response.get("success"):
        raise HTTPException(status_code=404, detail=convex_response.get("message", "Notes not found for user"))
    actual_notes_list = convex_response.get("data", {}).get("notes")
    if actual_notes_list is None:
        raise HTTPException(status_code=404, detail="Notes data not found in Convex response or structure mismatch")
    return {"success": True, "data": actual_notes_list}

from pydantic import BaseModel, Extra, ValidationError

class SmartNoteUpdateModel(BaseModel, extra=Extra.allow):
    content: str | None = None
    platform: str | None = None
    type: str | None = None
    templateInput: dict | None = None
    analysisId: str | None = None
    # Accept any extra fields, but only update allowed fields

@router.put("/{note_id}")
@router.patch("/{note_id}")
async def update_smart_note(request: Request, note_id: str, update_fields: Dict[str, Any]) -> Dict[str, Any]:
    """
    Robust save/update endpoint for Smart Notes. If note exists, update it; if not, create it (upsert).
    Accepts all relevant fields, validates input, returns full note, warns on unknown fields, and enforces ownership.
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")

    allowed_fields = {"content", "platform", "type", "templateInput", "analysisId"}
    update_fields_filtered = {k: v for k, v in update_fields.items() if k in allowed_fields and v is not None}
    extra_fields = [k for k in update_fields if k not in allowed_fields]
    if extra_fields:
        print(f"Warning: Ignoring extra fields in update_smart_note: {extra_fields}")

    if not update_fields_filtered:
        raise HTTPException(status_code=400, detail="No valid fields provided for update. Allowed: content, platform, type, templateInput, analysisId.")

    # Type checking for common fields
    if "content" in update_fields_filtered and not isinstance(update_fields_filtered["content"], str):
        raise HTTPException(status_code=400, detail="'content' field must be a string.")
    if "platform" in update_fields_filtered and not isinstance(update_fields_filtered["platform"], str):
        raise HTTPException(status_code=400, detail="'platform' field must be a string.")
    if "type" in update_fields_filtered and not isinstance(update_fields_filtered["type"], str):
        raise HTTPException(status_code=400, detail="'type' field must be a string.")
    if "templateInput" in update_fields_filtered and not isinstance(update_fields_filtered["templateInput"], dict):
        raise HTTPException(status_code=400, detail="'templateInput' field must be a dictionary/object.")
    if "analysisId" in update_fields_filtered and not isinstance(update_fields_filtered["analysisId"], str):
        raise HTTPException(status_code=400, detail="'analysisId' field must be a string.")

    # Try to update the note; if not found, create it (upsert)
    update_response = await update_note(note_id, user_id=user_id, update_fields=update_fields_filtered)
    if update_response.get("success"):
        # Get the full, updated note
        get_response = await get_note_by_id(note_id, user_id)
        if get_response.get("success") and get_response.get("data"):
            return {"success": True, "data": get_response["data"], "message": "Note updated successfully"}
        else:
            return {"success": True, "data": update_response.get("data"), "message": "Note updated, but could not fetch full note data."}
    else:
        # If update failed due to not found, try to create the note (upsert)
        error_msg = update_response.get("message", "Failed to update note")
        if "not found" in error_msg.lower() or "does not exist" in error_msg.lower():
            # Compose creation payload
            from app.convex_toolkit.api.smart_note_convex import create_note
            create_payload = update_fields_filtered.copy()
            create_payload["noteId"] = note_id
            create_payload["userId"] = user_id
            create_resp = await create_note(create_payload)
            if create_resp.get("success"):
                return {"success": True, "data": create_resp.get("data"), "message": "Note created successfully (upsert)."}
            else:
                raise HTTPException(status_code=400, detail=f"Failed to create note after update not found: {create_resp.get('message')}")
        raise HTTPException(status_code=400, detail=error_msg)


@router.delete("/{note_id}")
async def delete_smart_note(request: Request, note_id: str) -> Dict[str, Any]:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in API key data")
    delete_response = await delete_note(note_id, user_id=user_id)
    if not delete_response.get("success"):
        raise HTTPException(status_code=400, detail=delete_response.get("message", "Failed to delete note"))
    return {"success": True, "message": "Note deleted successfully", "data": delete_response.get("data")}

@router.post("/generate-prompts")
async def generate_prompts(request: Request):
    body = await request.json()
    note_id = body.get("noteId")
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    platform = body.get("platform")
    if not note_id or not user_id:
        raise HTTPException(status_code=400, detail="Missing noteId or userId in request body")
    note_response = await get_note_by_id(note_id, user_id)
    if not note_response.get("success") or not note_response.get("data"):
        raise HTTPException(status_code=404, detail="Note not found or not accessible")
    note_content = note_response.get("data", {}).get("content")
    note_type = note_response.get("data", {}).get("type", "unknown")
    content_category = note_response.get("data", {}).get("platform", platform or "unknown")
    if not note_content:
        raise HTTPException(status_code=404, detail="Note content is empty or missing")
    agent = SmartNoteGemini()
    agent_request = agent.SmartNoteRequest(
        content_note=note_content,
        note_type=note_type,
        content_category=content_category
    )
    ai_response = await agent.analyze_note_content(agent_request)
    if not ai_response:
        raise HTTPException(status_code=500, detail="AI did not return any prompts")
    try:
        prompts = json.loads(ai_response)
        if isinstance(prompts, dict) and "prompts" in prompts:
            prompts = prompts["prompts"]
        if not isinstance(prompts, list):
            prompts = [str(prompts)]
    except Exception:
        prompts = [line.strip() for line in ai_response.split("\n") if line.strip()]
    return {"prompts": prompts}