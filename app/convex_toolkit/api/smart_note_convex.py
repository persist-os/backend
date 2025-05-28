import time
from typing import Dict, Any, Optional, List
from .base import call_convex_api, format_api_response
import os

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def create_note(
    user_id: str,
    content: str,
    platform: str,
    created_at: int,
    type: Optional[str] = None,
    template_input: Optional[dict] = None,
    analysis_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new SmartNote in Convex with only the fields expected by the Convex mutation.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {
        "userId": user_id,
        "content": content,
        "platform": platform,
        "createdAt": created_at,
        "type": type,
        "templateInput": template_input,
        "analysisId": analysis_id,
    }
    # Remove None values for optional fields
    args = {k: v for k, v in args.items() if v is not None}
    try:
        response = await call_convex_api("api/notes/create", method="POST", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error creating note: {str(e)}")

async def create_analysis(note_id: str, platform: str, output: Optional[dict] = None, error: Optional[str] = None) -> Dict[str, Any]:
    """
    Create a new analysis in Convex, linked to a note.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {
        "noteId": note_id,
        "platform": platform,
        "output": output or {},
        "error": error,
        "createdAt": int(time.time() * 1000),
    }
    try:
        response = await call_convex_api("analyses:create", method="POST", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error creating analysis: {str(e)}")

async def update_note_with_analysis(note_id: str, analysis_id: str) -> Dict[str, Any]:
    """
    Update a note with its linked analysisId.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {
        "_id": note_id,
        "analysisId": analysis_id,
    }
    try:
        response = await call_convex_api("notes:update", method="POST", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error updating note with analysisId: {str(e)}")

async def get_notes_by_user(user_id: str) -> Dict[str, Any]:
    """
    Query notes for a given user.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"api/users/{user_id}/notes"
    try:
        response = await call_convex_api(path, method="GET", args={})
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying notes: {str(e)}")

async def get_analysis_by_note(note_id: str) -> Dict[str, Any]:
    """
    Query analysis for a given note.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {"noteId": note_id}
    try:
        response = await call_convex_api("analyses:getByNote", method="GET", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying analysis: {str(e)}")

async def get_note_by_id(note_id: str, user_id: str) -> Dict[str, Any]:
    """
    Fetch a single note by its noteId, requiring userId for the Convex query.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"api/notes/{note_id}"
    args = {"userId": user_id} # Pass userId as a query parameter
    
    try:
        # The call_convex_api function will handle passing args as query parameters for GET requests
        return await call_convex_api(path, method="GET", args=args)
    except Exception as e:
        return format_api_response(False, error=f"Error querying note: {str(e)}")

async def get_previous_analyses(note_id: str = None, user_id: str = None, platform: str = None, limit: int = 3) -> list:
    """
    Fetch previous analyses for a note, or for a user/platform if note_id is not provided.
    Returns a list of analysis dicts, most recent first.
    """
    if not CONVEX_HTTP_URL:
        return []
    try:
        if note_id:
            # Fetch analyses for this note
            args = {"noteId": note_id}
            response = await call_convex_api("analyses:getByNote", method="GET", args=args)
            if response.get("success") and response.get("data"):
                return response["data"] if isinstance(response["data"], list) else [response["data"]]
            return []
        elif user_id and platform:
            # Fetch recent analyses for this user and platform
            args = {"userId": user_id, "platform": platform, "limit": limit}
            response = await call_convex_api("analyses:getByUserPlatform", method="GET", args=args)
            if response.get("success") and response.get("data"):
                return response["data"]
            return []
        else:
            return []
    except Exception as e:
        return []

async def update_note(note_id: str, user_id: str, update_fields: dict) -> Dict[str, Any]:
    """
    Update a SmartNote in Convex by noteId with the provided fields, requiring userId for auth.
    Uses PATCH /api/notes/:noteId
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"api/notes/{note_id}"
    # Construct the request body as expected by the Convex HTTP endpoint
    request_body = {
        "userId": user_id,
        "updates": update_fields
    }
    
    try:
        response = await call_convex_api(path, method="PATCH", args=request_body)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error updating note: {str(e)}")

async def delete_note(note_id: str, user_id: str) -> Dict[str, Any]:
    """
    Delete a SmartNote in Convex by noteId, requiring userId for auth.
    Uses DELETE /api/notes/:noteId
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"api/notes/{note_id}"
    # Construct the request body as expected by the Convex HTTP endpoint
    request_body = {"userId": user_id}
    
    try:
        # Note: call_convex_api sends 'args' as JSON body for DELETE requests
        response = await call_convex_api(path, method="DELETE", args=request_body)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error deleting note: {str(e)}")

async def get_smart_note_analyses_by_user(user_id: str, limit: int = 5) -> list:
    """
    Fetch the most recent Smart Note analyses for a user.
    """
    if not CONVEX_HTTP_URL:
        return []
    try:
        args = {"userId": user_id, "limit": limit}
        response = await call_convex_api("analyses:getByUser", method="GET", args=args)
        if response.get("success") and response.get("data"):
            return response["data"]
        return []
    except Exception as e:
        return [] 