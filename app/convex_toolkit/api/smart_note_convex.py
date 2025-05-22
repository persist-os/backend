import time
from typing import Dict, Any, Optional, List
from .base import call_convex_api, format_api_response
import os

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def create_note(
    user_id: str,
    title: str,
    content: str,
    important: Optional[bool] = False,
    type: Optional[str] = None,
    tags: Optional[List[str]] = None,
    references: Optional[List[dict]] = None,
    created_at: Optional[int] = None,
    updated_at: Optional[int] = None
) -> Dict[str, Any]:
    """
    Create a new SmartNote in Convex with the updated schema.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    args = {
        "userId": user_id,
        "title": title,
        "content": content,
        "important": important if important is not None else False,
        "type": type,
        "tags": tags or [],
        "references": references or [],
        "createdAt": created_at or int(time.time() * 1000),
        "updatedAt": updated_at or int(time.time() * 1000),
    }
    # Remove None values for optional fields
    args = {k: v for k, v in args.items() if v is not None}
    try:
        response = await call_convex_api("notes:create", method="POST", args=args)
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
    args = {"userId": user_id}
    try:
        response = await call_convex_api("notes:getByUser", method="GET", args=args)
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