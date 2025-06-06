from fastapi import APIRouter, HTTPException, Body, Depends, Request, status
from typing import List, Dict, Any
from pydantic import BaseModel
from app.convex_toolkit.api.smart_note_convex import get_notes_by_user, get_smart_note_analyses_by_user
from app.agents.smart_notes.smart_notes_ideas.agent import idea_agent
from app.agents.smart_notes.title_generator.agent import title_agent
from app.models.smart_note import TitleGenerationRequest, TitleGenerationResponse
from app.convex_toolkit.api.smart_note_convex import get_note_by_id, update_note
from app.agents.chat_engine.user_info_fetcher import get_user_info, format_user_info


class SmartNoteIdeasRequest(BaseModel):
    platform: str
    limit: int = 5

router = APIRouter(prefix="/smart-note/ideas", tags=["Smart Notes"])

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

@router.post("/generate", response_model=Dict[str, Any], summary="Generate Smart Note Ideas", response_description="Ideas generated successfully", tags=["Smart Notes"])
async def generate_hybrid_ideas(
    body: SmartNoteIdeasRequest,
    request: Request
) -> Dict[str, Any]:
    """
    Generate AI-powered smart note ideas for a user.
    
    - **platform**: Platform name (required)
    - **limit**: Number of ideas to generate (default: 5)
    
    Requires Authorization header with a valid API key.
    """
    print("[SMART-NOTE-IDEAS] PARSED BODY:", body)
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found in request state (authentication failed)")
    platform = body.platform
    limit = body.limit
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
    
    # Fetch analyses - handle case when analyses endpoint is not available
    try:
        analyses_response = await get_smart_note_analyses_by_user(user_id, limit)
        if analyses_response.get("success"):
            # Properly unwrap analyses data - may be in 'data' or directly in response
            analyses = unwrap_convex_data(analyses_response)
            if not isinstance(analyses, list):
                analyses = []
        else:
            # If analyses can't be fetched, just use an empty list
            analyses = []
            print(f"Warning: Failed to fetch analyses: {analyses_response.get('message')}")
    except Exception as e:
        # Log the error but continue with empty analyses
        print(f"Error fetching analyses: {str(e)}")
        analyses = []
        
    analyses_for_platform = [a for a in analyses if a.get("platform") == platform]
    analyses_summary = summarize_smartnote_analyses(analyses_for_platform)
    
    # Pass structured context to the new ideas agent
    base_context_string = (
        f"Platform: {platform}\n"
        f"User's raw notes:\n{notes_summary}\n\n"
        f"Previous analyses:\n{analyses_summary}\n\n"
    )
    
    # Add persona context if available
    context_string = base_context_string
    try:
        user_info = await get_user_info(user_id)
        if user_info:
            context_string = format_user_info(base_context_string, user_info)
            print(f"[SMART-NOTE-IDEAS] Added persona context for user {user_id}")
    except Exception as e:
        print(f"[SMART-NOTE-IDEAS] Failed to fetch persona context for user {user_id}: {str(e)}")
        # Continue without persona context
    
    result = await idea_agent.arun(context_string)
    
    # Handle Agno RunResponse objects, which wrap the actual structured response
    # Need to extract the actual ideas from within the RunResponse
    if hasattr(result, 'content') and hasattr(result, 'event') and result.event == 'RunResponse':
        # Extract from RunResponse.content which holds our SmartNoteIdeasResponse
        if hasattr(result.content, 'ideas_content') and isinstance(result.content.ideas_content, list):
            # Now process the ideas from the simplified SmartNoteIdeasResponse
            formatted_ideas = []
            ideas_content = result.content.ideas_content
            ideas_summaries = getattr(result.content, 'ideas_summaries', [])
            ideas_steps = getattr(result.content, 'ideas_steps', [])
            
            # Combine the separate lists into structured ideas
            for i, content in enumerate(ideas_content):
                idea = {"content": content}
                if i < len(ideas_summaries) and ideas_summaries[i]:
                    idea["summary"] = ideas_summaries[i]
                if ideas_steps:
                    # For now, include all steps with each idea (could be improved)
                    idea["actionable_steps"] = ideas_steps
                formatted_ideas.append(idea)
            
            return {"ideas": formatted_ideas}
    
    # Direct extraction from result if it's a SmartNoteIdeasResponse
    elif hasattr(result, 'ideas_content') and isinstance(result.ideas_content, list):
        # Convert to dict for serialization, this guarantees no Timer objects
        formatted_ideas = []
        ideas_content = result.ideas_content
        ideas_summaries = getattr(result, 'ideas_summaries', [])
        ideas_steps = getattr(result, 'ideas_steps', [])
        
        # Combine the separate lists into structured ideas
        for i, content in enumerate(ideas_content):
            idea = {"content": content}
            if i < len(ideas_summaries) and ideas_summaries[i]:
                idea["summary"] = ideas_summaries[i]
            if ideas_steps:
                # For now, include all steps with each idea
                idea["actionable_steps"] = ideas_steps
            formatted_ideas.append(idea)
        
        return {"ideas": formatted_ideas}
    else:
        # Fallback to our previous robust handling if something goes wrong
        import json
        # Defensive: flatten and sanitize
        if isinstance(result, str):
            ideas = [{"content": i.strip("-• ")} for i in result.split("\n") if i.strip()]
        elif isinstance(result, list):
            ideas = [{"content": str(idea)} for idea in result]
        elif isinstance(result, dict):
            # Try to extract ideas array
            if "ideas" in result and isinstance(result["ideas"], list):
                ideas = [{"content": str(idea)} for idea in result["ideas"]]
            else:
                # Fallback: stringify values
                ideas = [{"content": str(v)} for v in result.values() if isinstance(v, (str, int, float))]
        else:
            # Fallback: stringify any other output
            ideas = [{"content": str(result)}]
        # Final serialization check
        try:
            json.dumps({"ideas": ideas})
        except Exception:
            ideas = [{"content": str(idea)} for idea in ideas]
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
    # For execution, you can use the same agent or another if needed
    base_context_string = (
        f"Platform: {body.get('platform', 'general')}\n"
        f"Idea: {idea}\n"
        f"Note: {note or ''}\n"
        f"Context: {context or ''}\n"
        f"User: {user_id}\n"
    )
    
    # Add persona context if available
    context_string = base_context_string
    try:
        user_info = await get_user_info(user_id)
        if user_info:
            context_string = format_user_info(base_context_string, user_info)
            print(f"[SMART-NOTE-IDEAS-EXECUTE] Added persona context for user {user_id}")
    except Exception as e:
        print(f"[SMART-NOTE-IDEAS-EXECUTE] Failed to fetch persona context for user {user_id}: {str(e)}")
        # Continue without persona context
    
    result = await idea_agent.arun(context_string)
    return {"result": result}

@router.post("/generate-title", response_model=TitleGenerationResponse)
async def generate_title_for_note(request: Request):
    """
    Generate a title for a note - IDEMPOTENT (only generates once per note).
    
    Safeguards:
    1. Checks titleGenerated flag before generation
    2. Returns existing title if already generated
    3. Atomic update to prevent race conditions
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication failed")
    
    body = await request.json()
    note_id = body.get("noteId")
    content = body.get("content", "")
    platform = body.get("platform", "general")
    
    # Validation
    if not note_id:
        raise HTTPException(status_code=400, detail="Note ID is required")
    if not content or len(content.strip()) < 10:
        raise HTTPException(status_code=400, detail="Insufficient content for title generation")
    
    try:
        # SAFEGUARD 1: Check if title already generated
        note = await get_note_by_id(note_id, user_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found")
            
        if note.get("titleGenerated", False):
            # Title already generated - return existing title
            return TitleGenerationResponse(
                success=True,
                title=note.get("title", "Untitled Note"),
                message="Title already generated",
                titleGenerated=True
            )
        
        # SAFEGUARD 2: Check if note already has a meaningful title
        existing_title = note.get("title", "").strip()
        if existing_title and existing_title != "Untitled Note" and existing_title != "":
            # Update titleGenerated flag for existing meaningful titles
            await update_note(note_id, {"titleGenerated": True}, user_id)
            return TitleGenerationResponse(
                success=True,
                title=existing_title,
                message="Existing title preserved",
                titleGenerated=True
            )
        
        # Build a richer context for the agent
        context = f"""
        Type: {note.get('type', '')}
        Tags: {', '.join(note.get('tags', []))}
        Content: {content}
        Analysis: {note.get('analysis', '')}

        Instructions:
        Generate a concise, meaningful title (max 60 characters) that captures the essence of the Content above. Only output the title, nothing else.
        """
        generated_title = title_agent.generate_title(context, platform)
        
        # SAFEGUARD 3: Atomic update with titleGenerated flag
        updated_note = await update_note(
            note_id, 
            {
                "title": generated_title,
                "titleGenerated": True  # Prevent future regeneration
            }, 
            user_id
        )
        
        if not updated_note:
            raise HTTPException(status_code=500, detail="Failed to update note")
        
        return TitleGenerationResponse(
            success=True,
            title=generated_title,
            message="Title generated successfully",
            titleGenerated=True
        )
        
    except Exception as e:
        # Log error but don't regenerate
        print(f"Title generation error for note {note_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Title generation failed: {str(e)}") 