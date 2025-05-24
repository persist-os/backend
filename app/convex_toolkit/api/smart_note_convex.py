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
    Creates a new SmartNote in the Convex backend with the specified fields.
    
    Args:
        user_id: The ID of the user creating the note.
        content: The content of the note.
        platform: The platform associated with the note.
        created_at: The creation timestamp in milliseconds.
        type: Optional type of the note.
        template_input: Optional template input data for the note.
        analysis_id: Optional analysis ID to associate with the note.
    
    Returns:
        A dictionary containing the API response, or an error response if the environment variable is missing or an exception occurs.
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
    Creates a new analysis entry in the Convex backend linked to a specific note.
    
    Args:
        note_id: The unique identifier of the note to associate with the analysis.
        platform: The platform context for the analysis (e.g., "web", "mobile").
        output: Optional analysis output data as a dictionary.
        error: Optional error message if the analysis failed.
    
    Returns:
        A dictionary containing the API response, including success status and any error messages.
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
    Updates a note by associating it with a specified analysis ID.
    
    Args:
        note_id: The unique identifier of the note to update.
        analysis_id: The analysis ID to link to the note.
    
    Returns:
        The API response as a dictionary indicating success or failure.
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
    Retrieves all SmartNotes associated with a specified user.
    
    Args:
        user_id: The unique identifier of the user whose notes are to be fetched.
    
    Returns:
        A dictionary containing the API response with the user's notes or an error message if the request fails.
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
    Retrieves the analysis associated with a specific note.
    
    Args:
        note_id: The unique identifier of the note whose analysis is to be fetched.
    
    Returns:
        A dictionary containing the analysis data for the note, or an error response if the request fails or the environment variable is missing.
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
    Retrieves a specific SmartNote by its ID, requiring user authorization.
    
    Args:
        note_id: The unique identifier of the note to retrieve.
        user_id: The user ID for authorization.
    
    Returns:
        A dictionary containing the note data if found, or an error response if retrieval fails.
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
    Retrieves previous analyses for a specific note or, if not provided, for a user and platform.
    
    If `note_id` is given, returns all analyses for that note. Otherwise, if both `user_id` and `platform` are provided, returns up to `limit` recent analyses for the user on that platform. Returns an empty list if no results are found or on error.
    
    Args:
        note_id: The ID of the note to fetch analyses for.
        user_id: The user ID to fetch analyses for if note_id is not provided.
        platform: The platform to filter analyses by when using user_id.
        limit: The maximum number of analyses to return when querying by user and platform.
    
    Returns:
        A list of analysis dictionaries, ordered from most recent to oldest.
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
    Updates a SmartNote with specified fields, requiring user authorization.
    
    Args:
        note_id: The unique identifier of the note to update.
        user_id: The user ID for authorization.
        update_fields: A dictionary of fields to update in the note.
    
    Returns:
        The API response as a dictionary indicating success or failure.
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
    Deletes a SmartNote by its ID, requiring user authorization.
    
    Args:
        note_id: The unique identifier of the note to delete.
        user_id: The user ID for authorization.
    
    Returns:
        A dictionary containing the API response indicating success or failure.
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