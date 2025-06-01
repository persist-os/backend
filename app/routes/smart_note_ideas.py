from fastapi import APIRouter, HTTPException, Body, Depends, Request, status
from typing import List, Dict, Any
from app.convex_toolkit.api.smart_note_convex import get_notes_by_user, get_smart_note_analyses_by_user


router = APIRouter(prefix="/smart-note/ideas", tags=["Smart Note Ideas"])

def summarize_smartnote_analyses(analyses: List[Dict[str, Any]]) -> str:
    summaries = []
    for a in analyses:
        topics = ', '.join(a.get("mainTopics", []))
        recommendations = ', '.join(a.get("recommendations", {}).get("immediate", []))
        summaries.append(f"Topics: {topics}\nImmediate Recommendations: {recommendations}")
    return "\n\n".join(summaries)

def summarize_notes(notes):
    if not notes:
        return "No raw notes found."
    return "\n".join([f"- {n.get('content', '')}" for n in notes])

def unwrap_convex_data(response, key=None):
    """Utility function to handle unwrapping potentially nested data in Convex responses."""
    if not response or not isinstance(response, dict):
        return []
        
    # If key is specified, try to get that specific key
    if key and key in response:
        data = response[key]
    else:
        # Otherwise, try to get data from the common patterns
        data = response.get("data")
        
    # Unwrap if double-wrapped (common in Convex responses)
    if isinstance(data, dict) and "data" in data:
        data = data["data"]
        
    # If still looking for a specific key and it's in the unwrapped data
    if key and isinstance(data, dict) and key in data:
        return data[key]
        
    return data or []

@router.post("/")
async def generate_hybrid_ideas(request: Request) -> Dict[str, Any]:
    body = await request.json()
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    platform = body.get("platform")
    limit = body.get("limit", 5)
    if not platform:
        raise HTTPException(status_code=400, detail="Platform is required")
    # Fetch and filter notes
    notes_response = await get_notes_by_user(user_id)
    if not notes_response.get("success"):
        raise HTTPException(status_code=404, detail=f"Failed to fetch notes: {notes_response.get('message')}")
    
    # Properly unwrap the notes data which might be nested
    notes = unwrap_convex_data(notes_response, "notes")
    if not isinstance(notes, list):
        notes = []
    
    notes_for_platform = [n for n in notes if n.get("platform") == platform]
    notes_summary = summarize_notes(notes_for_platform)
    
    # Fetch analyses  
    analyses_response = await get_smart_note_analyses_by_user(user_id, limit)
    if not analyses_response.get("success"):
        raise HTTPException(status_code=404, detail=f"Failed to fetch analyses: {analyses_response.get('message')}")
    
    # Properly unwrap analyses data - may be in 'data' or directly in response
    analyses = unwrap_convex_data(analyses_response)
    if not isinstance(analyses, list):
        analyses = []
        
    analyses_for_platform = [a for a in analyses if a.get("platform") == platform]
    analyses_summary = summarize_smartnote_analyses(analyses_for_platform)
    # Build prompt based on both notes and analyses
    prompt = (
        f"Here are the user's raw notes for {platform}:\n{notes_summary}\n\n"
        f"Here are their previous analyses for {platform}:\n{analyses_summary}\n\n"
        "Based on both, suggest at least 3 new, unique, actionable content ideas for this platform. "
        "Avoid repeating previous ideas. Be specific and creative."
    )
    agent = SmartNoteGemini()
    ideas = agent.run(prompt)
    if isinstance(ideas, str):
        ideas = [i.strip() for i in ideas.split('\n') if i.strip()]
    return {"ideas": ideas}

@router.post("/execute")
async def execute_smartnote_idea(request: Request) -> Dict[str, Any]:
    body = await request.json()
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    idea = body.get("idea")
    note = body.get("note")
    context = body.get("context")
    agent_input = f"User: {user_id}\nIdea: {idea}\n"
    if note:
        agent_input += f"Note: {note}\n"
    if context:
        agent_input += f"Context: {context}\n"
    agent = SmartNoteGemini()
    result = agent.run(agent_input)
    return {"result": result} 