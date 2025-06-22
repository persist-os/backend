import time
from typing import Dict, Any, Optional, List
from .base import call_convex_api, format_api_response
import os

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def is_valid_convex_id(id_str: str, expected_length: int = 25) -> bool:
    # Convex IDs are typically long, base64-like strings (often 25+ chars)
    return isinstance(id_str, str) and len(id_str) >= expected_length

async def create_analysis(note_id: str, platform: str, output: Optional[dict] = None, error: Optional[str] = None) -> Dict[str, Any]:
    """
    Create a new analysis in Convex, linked to a note.
    
    Corresponds to: POST /api/analyses/create
    
    Args:
        note_id: The note ID to link the analysis to
        platform: Platform name
        output: Analysis output data
        error: Error message if analysis failed
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    args = {
        "noteId": note_id,
        "platform": platform,
        "output": output or {},
        "error": error,
    }
    
    try:
        response = await call_convex_api("api/analyses/create", method="POST", args=args)
        # Response: { success, analysisId }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error creating analysis: {str(e)}")

async def update_note_with_analysis(note_id: str, analysis_id: str, user_id: str) -> Dict[str, Any]:
    """
    Link an analysis to a note.
    
    Corresponds to: POST /api/notes/:noteId/link-analysis
    
    Args:
        note_id: The note ID to link to
        analysis_id: The analysis ID to link
        user_id: User ID for authorization
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"api/notes/{note_id}/link-analysis"
    args = {
        "analysisId": analysis_id,
        "userId": user_id,
    }
    
    try:
        response = await call_convex_api(path, method="POST", args=args)
        # Response: { success, data }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error linking analysis to note: {str(e)}")

async def get_note_by_id(note_id: str, user_id: str) -> Dict[str, Any]:
    """
    Fetch a single note by its noteId, requiring userId for authorization.
    
    Corresponds to: GET /api/notes/:noteId?userId={user_id}
    
    Args:
        note_id: The note ID to fetch
        user_id: User ID for authorization
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    path = f"api/notes/{note_id}"
    args = {"userId": user_id}  # Pass userId as query parameter
    
    try:
        response = await call_convex_api(path, method="GET", args=args)
        # Response: { success, note }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying note: {str(e)}")

async def get_notes_by_user(user_id: str) -> Dict[str, Any]:
    """
    Query all notes for a given user.
    
    Corresponds to: GET /api/users/:userId/notes
    
    Args:
        user_id: The user ID to get notes for
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(user_id, expected_length=20):  # Adjust expected length as needed for your user IDs
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    path = f"api/users/{user_id}/notes"
    try:
        response = await call_convex_api(path, method="GET", args={})
        # Response: { success, notes }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying notes: {str(e)}")

async def get_previous_analyses(note_id: str = None, user_id: str = None, platform: str = None, limit: int = 3) -> list:
    """
    Fetch previous analyses for a note, or for a user/platform if note_id is not provided.
    Returns a list of analysis dicts, most recent first.
    
    Uses multiple endpoints:
    - GET /api/notes/:noteId/analyses (if note_id provided)
    - GET /api/analyses/by-user-platform (if user_id and platform provided)
    """
    if not CONVEX_HTTP_URL:
        return []
    
    try:
        if note_id:
            if not is_valid_convex_id(note_id):
                return {}
            # Fetch analyses for this specific note
            path = f"api/notes/{note_id}/analyses"
            response = await call_convex_api(path, method="GET", args={})
            # Response: { success, analyses }
            return response
        elif user_id and platform:
            if not is_valid_convex_id(user_id, expected_length=20):
                return {}
            # Fetch recent analyses for this user and platform
            path = "api/analyses/by-user-platform"
            args = {"userId": user_id, "platform": platform, "limit": limit}
            response = await call_convex_api(path, method="GET", args=args)
            # Response: { success, data }
            return response
        else:
            return {}
    except Exception as e:
        return {}

async def get_smart_note_analyses_by_user(user_id: str, limit: int = 5) -> list:
    """
    Fetch the most recent Smart Note analyses for a user.
    
    Corresponds to: GET /api/analyses/by-user/:userId?limit={limit}
    """
    if not CONVEX_HTTP_URL:
        return []
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return []
    
    try:
        path = f"api/analyses/by-user/{user_id}"
        args = {"limit": limit}
        response = await call_convex_api(path, method="GET", args=args)
        # Response: { success, data }
        return response
    except Exception as e:
        return {}

async def delete_note(note_id: str, user_id: str) -> Dict[str, Any]:
    """
    Delete a SmartNote in Convex by noteId, requiring userId for auth.
    
    Corresponds to: DELETE /api/notes/:noteId
    
    Args:
        note_id: The note ID to delete
        user_id: User ID for authorization
    
    Response: { success, message }
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    path = f"api/notes/{note_id}"
    # Construct the request body as expected by the Convex HTTP endpoint
    request_body = {"userId": user_id}
    
    try:
        response = await call_convex_api(path, method="DELETE", args=request_body)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error deleting note: {str(e)}")

async def get_analyses_by_note(note_id: str) -> Dict[str, Any]:
    """
    Query analyses for a given note.
    
    Corresponds to: GET /api/notes/:noteId/analyses
    
    Args:
        note_id: The note ID to get analyses for
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    path = f"api/notes/{note_id}/analyses"
    try:
        response = await call_convex_api(path, method="GET", args={})
        # Response: { success, analyses }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying analyses: {str(e)}")

async def update_note(note_id: str, updates: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    """
    Update a note with new field values.
    
    Corresponds to: PATCH /api/notes/:noteId
    
    Args:
        note_id: The note ID to update
        updates: Dictionary of fields to update (e.g., {"title": "New Title", "titleGenerated": True})
        user_id: User ID for authorization
    
    Response: { success, note }
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    path = f"api/notes/{note_id}"
    # Include userId in the request body along with the updates
    request_body = {
        "userId": user_id,
        "updates": updates  # Put updates under the 'updates' key
    }
    
    try:
        response = await call_convex_api(path, method="PATCH", args=request_body)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error updating note: {str(e)}")

async def create_note(note_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create a new note in Convex.
    
    Corresponds to: POST /api/notes/create
    
    Args:
        note_data: Dictionary containing note data including userId, content, title, etc.
    
    Response: { success, note, noteId }
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    # Validate required fields
    if not note_data.get("userId"):
        return format_api_response(False, error="userId is required")
    
    if not note_data.get("content"):
        return format_api_response(False, error="content is required")
    
    user_id = note_data.get("userId")
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    path = "api/notes/create"
    
    try:
        response = await call_convex_api(path, method="POST", args=note_data)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error creating note: {str(e)}") 