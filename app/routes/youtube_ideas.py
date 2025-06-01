from fastapi import APIRouter, HTTPException, Body
from typing import List, Dict, Any
from app.convex_toolkit.api.youtube_analysis import get_youtube_analyses_by_user
from app.agents.youtube.agent import youtube_agent
from app.models.youtube_models import YouTubeAnalysisResponse

router = APIRouter(prefix="/smart-note/ideas/youtube", tags=["YouTube Ideas"])

def summarize_analyses(analyses: List[Dict[str, Any]]) -> str:
    summaries = []
    for a in analyses:
        try:
            analysis = YouTubeAnalysisResponse(**a) if not isinstance(a, YouTubeAnalysisResponse) else a
            topics = ', '.join(analysis.mainTopics)
            titles = ', '.join(analysis.suggestionsForNextVideos.potentialTitles)
            summaries.append(f"Topics: {topics}\nSuggested Titles: {titles}")
        except Exception:
            continue
    return "\n\n".join(summaries)

@router.post("/")
async def generate_youtube_ideas(userId: str, limit: int = 5) -> Dict[str, Any]:
    analyses = await get_youtube_analyses_by_user(userId, limit)
    if not analyses:
        raise HTTPException(status_code=404, detail="No YouTube analyses found for user.")
    summary = summarize_analyses(analyses)
    prompt = (
        "Based on the following YouTube video analyses and their suggested next video ideas, "
        "suggest 3 new, personalized YouTube video ideas that are different from what has already been done. "
        "Be specific and actionable.\n\n"
        f"{summary}"
    )
    # Use the real youtube_agent to generate ideas
    ideas = youtube_agent.run(prompt)
    # If the agent returns a string, split into ideas; if list, use as is
    if isinstance(ideas, str):
        ideas = [i.strip() for i in ideas.split('\n') if i.strip()]
    return {"ideas": ideas}

@router.post("/execute")
async def execute_youtube_idea(
    userId: str = Body(...),
    idea: str = Body(...),
    note: str = Body(None),
    context: dict = Body(None)
) -> Dict[str, Any]:
    """
    Execute a selected YouTube idea/prompt using the YouTube agent.
    """
    # Build the agent input (can be customized as needed)
    agent_input = f"User: {userId}\nIdea: {idea}\n"
    if note:
        agent_input += f"Note: {note}\n"
    if context:
        agent_input += f"Context: {context}\n"

    # Use the real youtube_agent to generate the final content
    result = youtube_agent.run(agent_input)
    return {"result": result} 