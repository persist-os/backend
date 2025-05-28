from fastapi import APIRouter, HTTPException, Body
from typing import List, Dict, Any
from app.convex_toolkit.api.smart_note_convex import get_smart_note_analyses_by_user
from app.agents.smart_note_gemini import SmartNoteGemini

router = APIRouter(prefix="/smart-note/ideas", tags=["Smart Note Ideas"])

def summarize_smartnote_analyses(analyses: List[Dict[str, Any]]) -> str:
    summaries = []
    for a in analyses:
        topics = ', '.join(a.get("mainTopics", []))
        recommendations = ', '.join(a.get("recommendations", {}).get("immediate", []))
        summaries.append(f"Topics: {topics}\nImmediate Recommendations: {recommendations}")
    return "\n\n".join(summaries)

@router.post("/")
async def generate_smartnote_ideas(userId: str, limit: int = 5) -> Dict[str, Any]:
    analyses = await get_smart_note_analyses_by_user(userId, limit)
    if not analyses:
        raise HTTPException(status_code=404, detail="No Smart Note analyses found for user.")
    summary = summarize_smartnote_analyses(analyses)
    prompt = (
        "Based on the following Smart Note analyses and their recommendations, "
        "suggest 3 new, personalized note ideas that are different from what has already been done. "
        "Be specific and actionable.\n\n"
        f"{summary}"
    )
    agent = SmartNoteGemini()
    ideas = agent.run(prompt)
    if isinstance(ideas, str):
        ideas = [i.strip() for i in ideas.split('\n') if i.strip()]
    return {"ideas": ideas}

@router.post("/execute")
async def execute_smartnote_idea(
    userId: str = Body(...),
    idea: str = Body(...),
    note: str = Body(None),
    context: dict = Body(None)
) -> Dict[str, Any]:
    agent_input = f"User: {userId}\nIdea: {idea}\n"
    if note:
        agent_input += f"Note: {note}\n"
    if context:
        agent_input += f"Context: {context}\n"
    agent = SmartNoteGemini()
    result = agent.run(agent_input)
    return {"result": result} 