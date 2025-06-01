from fastapi import APIRouter, HTTPException, Body, Depends, Request, status
from typing import List, Dict, Any
from app.convex_toolkit.api.smart_note_convex import get_notes_by_user, get_smart_note_analyses_by_user
from app.agents.smart_note_gemini import SmartNoteGemini
from app.routes.smart_note import verify_api_key  # Reuse the dependency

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

@router.post("/")
async def generate_hybrid_ideas(request: Request, key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    body = await request.json()
    user_id = key_data.get("user_id")
    platform = body.get("platform")
    limit = body.get("limit", 5)
    if not platform:
        raise HTTPException(status_code=400, detail="Platform is required")
    # Fetch and filter notes
    notes_response = await get_notes_by_user(user_id)
    notes = notes_response.get("data", {}).get("notes", [])
    notes_for_platform = [n for n in notes if n.get("platform") == platform]
    notes_summary = summarize_notes(notes_for_platform)
    # Fetch analyses  
    analyses = await get_smart_note_analyses_by_user(user_id, limit)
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
async def execute_smartnote_idea(request: Request, key_data: Dict[str, Any] = Depends(verify_api_key)) -> Dict[str, Any]:
    body = await request.json()
    user_id = key_data.get("user_id")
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