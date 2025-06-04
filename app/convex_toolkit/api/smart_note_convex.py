import time
from typing import Dict, Any, Optional, List
from .base import call_convex_api, format_api_response
import httpx
import os

# Safely retrieve CONVEX_HTTP_URL and handle missing variable
CONVEX_HTTP_URL = os.environ.get("CONVEX_HTTP_URL")
if not CONVEX_HTTP_URL:
    raise RuntimeError("CONVEX_HTTP_URL environment variable is not set. Please set it in your environment to continue.")

import re

def is_valid_convex_id(id_str: str, expected_length: int = 25) -> bool:
    # Convex IDs are typically long, base64-like strings (often 25+ chars)
    # Base64 URL-safe characters: A-Z, a-z, 0-9, -, _
    if not isinstance(id_str, str) or len(id_str) < expected_length:
        return False
    # Check for valid base64-like characters
    return bool(re.match(r'^[A-Za-z0-9_-]+$', id_str))

async def create_note(payload: dict) -> dict:
    """
    Create a new SmartNote in Convex.
    Corresponds to: POST /api/notes
    Args:
        payload: Dictionary of fields for the new note (must include userId, content, platform, etc.)
    Returns:
        Convex API response with success flag and created note data.
    """
    try:
        response = await call_convex_api("/createNote", method="POST", args=payload)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error creating note: {str(e)}")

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
    args = {
        "noteId": note_id,
        "platform": platform,
        "output": output or {},
        "error": error,
    }
    
    try:
        # Consider using logging if debug output is needed
        # import logging
        # logger = logging.getLogger(__name__)
        # logger.debug(f"call_convex_api sending: {args}")
        response = await call_convex_api("/createAnalysis", method="POST", args=args)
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
    args = {"noteId": note_id, "analysisId": analysis_id, "userId": user_id}
    try:
        response = await call_convex_api("/linkAnalysisToNote", method="POST", args=args)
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
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    args = {"noteId": note_id, "userId": user_id}
    try:
        response = await call_convex_api("/getNote", method="GET", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error fetching note by id: {str(e)}")

async def get_notes_by_user(user_id: str) -> Dict[str, Any]:
    """
    Query all notes for a given user.
    
    Corresponds to: GET /api/users/:userId/notes
    
    Args:
        user_id: The user ID to get notes for
    """
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    args = {"userId": user_id}
    try:
        response = await call_convex_api("/getNotesByUser", method="GET", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error fetching notes by user: {str(e)}")

async def get_previous_analyses(note_id: str = None, user_id: str = None, platform: str = None, limit: int = 3) -> dict:
    """
    Fetch previous analyses for a note, or for a user/platform if note_id is not provided.
    Returns a dict with success flag and data or error message.
    
    Uses multiple endpoints:
    - GET /api/notes/:noteId/analyses (if note_id provided)
    - GET /api/analyses/by-user-platform (if user_id and platform provided)
    """
    try:
        if note_id:
            if not is_valid_convex_id(note_id):
                return format_api_response(False, error=f"Invalid note_id format: {note_id}")
            # Fetch analyses for this specific note
            response = await call_convex_api("/getAnalysesByNote", method="GET", args={"noteId": note_id})
            return response
        elif user_id and platform:
            if not is_valid_convex_id(user_id, expected_length=20):
                return format_api_response(False, error=f"Invalid user_id format: {user_id}")
            # Fetch recent analyses for this user and platform
            response = await call_convex_api("/getAnalysesByUserPlatform", method="GET", args={"userId": user_id, "platform": platform, "limit": limit})
            return response
        else:
            return format_api_response(False, error="Must provide either note_id or both user_id and platform.")
    except Exception as e:
        return format_api_response(False, error=f"Error fetching previous analyses: {str(e)}")

async def get_smart_note_analyses_by_user(user_id: str, limit: int = 5) -> dict:
    """
    Fetch the most recent Smart Note analyses for a user.
    
    Corresponds to: GET /api/analyses/by-user/:userId?limit={limit}
    """
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    try:
        response = await call_convex_api("/getAnalysesByUser", method="GET", args={"userId": user_id, "limit": limit})
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error fetching smart note analyses: {str(e)}")

async def update_note(note_id: str, user_id: str, update_fields: dict) -> Dict[str, Any]:
    """
    Update a SmartNote in Convex by noteId with the provided fields, requiring userId for auth.
    
    Corresponds to: PATCH /api/notes/:noteId
    
    Args:
        note_id: The note ID to update
        user_id: User ID for authorization
        update_fields: Dictionary of fields to update
    """
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    payload = {"noteId": note_id, "updates": update_fields, "userId": user_id}
    try:
        response = await call_convex_api("/updateNote", method="PATCH", args=payload)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error updating note: {str(e)}")

async def delete_note(note_id: str, user_id: str) -> Dict[str, Any]:
    """
    Delete a SmartNote in Convex by noteId, requiring userId for auth.
    
    Corresponds to: DELETE /api/notes/:noteId
    
    Args:
        note_id: The note ID to delete
        user_id: User ID for authorization
    
    Response: { success, message }
    """
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    args = {"noteId": note_id, "userId": user_id}
    try:
        response = await call_convex_api("/deleteNote", method="DELETE", args=args)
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
    if not is_valid_convex_id(note_id):
        return format_api_response(False, error=f"Invalid note_id format: {note_id}")
    
    try:
        response = await call_convex_api("/getAnalysesByNote", method="GET", args={"noteId": note_id})
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error fetching analyses by note: {str(e)}") 