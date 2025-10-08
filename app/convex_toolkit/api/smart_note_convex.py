import time
from typing import Dict, Any, Optional, List
from .base import call_convex_api, format_api_response
import os
import logging

# Add logger
logger = logging.getLogger(__name__)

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

async def get_notes_by_user(user_id: str, limit: int = 50, cursor: Optional[str] = None, 
                          filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Query notes for a given user with pagination and filtering support.
    
    Corresponds to: GET /api/users/:userId/notes
    
    Args:
        user_id: The user ID to get notes for
        limit: Number of notes to fetch (default: 50)
        cursor: Pagination cursor for getting next page
        filters: Optional filters (type, important, tags)
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(user_id, expected_length=20):  # Adjust expected length as needed for your user IDs
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    path = f"api/users/{user_id}/notes"
    
    # Build query parameters
    query_params = {}
    if limit:
        query_params["numItems"] = str(limit)
    if cursor:
        query_params["cursor"] = cursor
    if filters:
        if filters.get("type"):
            query_params["type"] = filters["type"]
        if filters.get("important") is not None:
            query_params["important"] = str(filters["important"]).lower()
        if filters.get("tags"):
            query_params["tags"] = ",".join(filters["tags"])
    
    try:
        response = await call_convex_api(path, method="GET", args=query_params)
        # Response: { success, notes, pagination }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying notes: {str(e)}")

async def get_recent_notes(user_id: str, limit: int = 10) -> Dict[str, Any]:
    """
    Get recent notes for a user, sorted by creation time (most recent first).
    
    This is a convenience function that calls get_notes_by_user with default sorting.
    
    Args:
        user_id: The user ID to get notes for
        limit: Number of recent notes to fetch (default: 10)
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    path = f"api/users/{user_id}/notes"
    
    # Get recent notes with default sorting (most recent first)
    query_params = {
        "numItems": str(limit),
        "sortField": "_creationTime",
        "sortOrder": "desc"
    }
    
    try:
        response = await call_convex_api(path, method="GET", args=query_params)
        # Response: { success, notes, pagination }
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error querying recent notes: {str(e)}")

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

async def update_note(note_id: Optional[str], updates: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    """
    Upsert a note: update if note_id is valid, otherwise create a new note.
    
    - If note_id is provided and valid, update the note (PATCH /api/notes/:noteId)
    - If note_id is missing or invalid, create a new note (POST /api/notes)
    
    Returns: { success, noteId, ... }
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    # Validate user_id
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")

    # If note_id is missing or invalid, create a new note
    if not note_id or not is_valid_convex_id(note_id):
        # Compose payload for note creation
        request_body = {"userId": user_id, **updates}
        try:
            response = await call_convex_api("api/notes", method="POST", args=request_body)
            logger.debug(f"[update_note CREATE] Raw response from call_convex_api: {response}")
            
            # Fix: Extract the actual Convex response from the wrapped format
            convex_response = response.get("data", {}) if response.get("success") else {}
            logger.debug(f"[update_note CREATE] Extracted convex_response: {convex_response}")
            
            # Expect response: { success, note: { _id: ... } }
            if response.get("success") and convex_response.get("note"):
                note_id = convex_response["note"].get("_id")
                logger.info(f"[update_note CREATE] Successfully created note with ID: {note_id}")
                if note_id:
                    # Return the noteId in the expected format
                    return {
                        "success": True,
                        "noteId": note_id,
                        "note": convex_response["note"]
                    }
                else:
                    logger.error("[update_note CREATE] Note created but no ID returned")
                    return format_api_response(False, error="Note created but no ID returned")
            else:
                # If not successful, return the error from the wrapper or Convex
                error_msg = response.get("message") or convex_response.get("error") or "Failed to create note"
                logger.error(f"[update_note CREATE] Failed to create note: {error_msg}")
                return format_api_response(False, error=error_msg)
        except Exception as e:
            return format_api_response(False, error=f"Error creating note: {str(e)}")

    # Otherwise, update the note as before
    path = f"api/notes/{note_id}"
    request_body = {
        "userId": user_id,
        "updates": updates
    }
    try:
        response = await call_convex_api(path, method="PATCH", args=request_body)
        logger.debug(f"[update_note UPDATE] Raw response from call_convex_api: {response}")
        
        # Fix: Extract the actual Convex response from the wrapped format
        convex_response = response.get("data", {}) if response.get("success") else {}
        logger.debug(f"[update_note UPDATE] Extracted convex_response: {convex_response}")
        
        if response.get("success"):
            logger.info(f"[update_note UPDATE] Successfully updated note with ID: {note_id}")
            # Return the noteId in the expected format
            return {
                "success": True,
                "noteId": note_id,
                "note": convex_response.get("note")
            }
        else:
            # If not successful, return the error from the wrapper or Convex
            error_msg = response.get("message") or convex_response.get("error") or "Failed to update note"
            logger.error(f"[update_note UPDATE] Failed to update note: {error_msg}")
            return format_api_response(False, error=error_msg)
    except Exception as e:
        return format_api_response(False, error=f"Error updating note: {str(e)}")

async def get_multiple_notes(note_ids: list, user_id: str) -> Dict[str, Any]:
    """
    Batch fetch multiple notes by their IDs.
    
    Args:
        note_ids: List of note IDs to fetch
        user_id: User ID for authorization
    
    Returns:
        Dict containing success status and list of notes
    """
    from ..convex_response_handler import unwrap_convex_response
    
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not note_ids or not isinstance(note_ids, list):
        return format_api_response(False, error="note_ids must be a non-empty list")
    
    if not is_valid_convex_id(user_id, expected_length=20):
        return format_api_response(False, error=f"Invalid user_id format: {user_id}")
    
    try:
        raw_response = await call_convex_api(
            "api/notes/getMultiple",
            method="POST",
            args={"noteIds": note_ids, "userId": user_id}
        )
        
        # Use response handler to unwrap the response
        wrapped = unwrap_convex_response(raw_response, context="get_multiple_notes")
        
        if wrapped.success:
            return {
                "success": True,
                "notes": wrapped.data if isinstance(wrapped.data, list) else []
            }
        else:
            return format_api_response(False, error=wrapped.error or "Failed to fetch multiple notes")
    except Exception as e:
        logger.error(f"[get_multiple_notes] Exception: {str(e)}")
        return format_api_response(False, error=f"Error fetching multiple notes: {str(e)}") 