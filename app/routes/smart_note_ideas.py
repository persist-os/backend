from fastapi import APIRouter, HTTPException, Body, Depends, Request, status
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from app.convex_toolkit.api.smart_note_convex import get_notes_by_user, get_smart_note_analyses_by_user
from app.agents.smart_notes.smart_notes_ideas.agent import idea_agent
from app.agents.smart_notes.title_generator.agent import title_agent
from app.agents.smart_notes.type_classifier.agent import type_classifier_agent
from app.models.smart_note import TitleGenerationRequest, TitleGenerationResponse, TypeClassificationRequest, TypeClassificationResponse
from app.convex_toolkit.api.smart_note_convex import get_note_by_id, update_note, create_note
from app.agents.chat_engine.user_info_fetcher import get_user_info


class SmartNoteIdeasRequest(BaseModel):
    platform: str
    limit: int = 5

class SaveWithTitleRequest(BaseModel):
    content: str = Field(..., description="Note content")
    platform: Optional[str] = Field("general", description="Platform context")
    type: str = Field("idea_bank", description="Initial note type")
    titleGenerated: Optional[bool] = Field(False, description="Whether title was already generated")

class SaveWithTitleResponse(BaseModel):
    success: bool
    noteId: Optional[str] = None
    title: Optional[str] = None
    type: str
    titleGenerated: bool = False
    typeGenerated: bool = False
    message: str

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

def extract_ideas_from_result(result):
    """
    Robustly extract a list of ideas from the agent result, always returning a list of dicts with at least 'content'.
    """
    # 1. If result is a RunResponse with .content
    if hasattr(result, 'content'):
        content = result.content
        # If content is a SmartNoteIdeasResponse
        if hasattr(content, 'ideas_content') and isinstance(content.ideas_content, list):
            ideas_content = content.ideas_content
            ideas_summaries = getattr(content, 'ideas_summaries', [])
            ideas_steps = getattr(content, 'ideas_steps', [])
            ideas_confidence = getattr(content, 'ideas_confidence', [])
            return [
                {
                    "content": ideas_content[i],
                    **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                    **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                    **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
                }
                for i in range(len(ideas_content))
            ]
        # If content is a dict
        if isinstance(content, dict) and "ideas_content" in content:
            ideas_content = content["ideas_content"]
            ideas_summaries = content.get("ideas_summaries", [])
            ideas_steps = content.get("ideas_steps", [])
            ideas_confidence = content.get("ideas_confidence", [])
            return [
                {
                    "content": ideas_content[i],
                    **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                    **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                    **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
                }
                for i in range(len(ideas_content))
            ]
    # 2. If result itself is a SmartNoteIdeasResponse
    if hasattr(result, 'ideas_content') and isinstance(result.ideas_content, list):
        ideas_content = result.ideas_content
        ideas_summaries = getattr(result, 'ideas_summaries', [])
        ideas_steps = getattr(result, 'ideas_steps', [])
        ideas_confidence = getattr(result, 'ideas_confidence', [])
        return [
            {
                "content": ideas_content[i],
                **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
            }
            for i in range(len(ideas_content))
        ]
    # 3. If result is a dict
    if isinstance(result, dict):
        if "ideas_content" in result:
            ideas_content = result["ideas_content"]
            ideas_summaries = result.get("ideas_summaries", [])
            ideas_steps = result.get("ideas_steps", [])
            ideas_confidence = result.get("ideas_confidence", [])
            return [
                {
                    "content": ideas_content[i],
                    **({"summary": ideas_summaries[i]} if i < len(ideas_summaries) and ideas_summaries[i] else {}),
                    **({"actionable_steps": ideas_steps} if ideas_steps else {}),
                    **({"confidence": ideas_confidence[i]} if i < len(ideas_confidence) else {})
                }
                for i in range(len(ideas_content))
            ]
        if "ideas" in result and isinstance(result["ideas"], list):
            # Already in the right format
            return result["ideas"]
    # 4. If result is a string, try to parse as JSON or split lines
    if isinstance(result, str):
        import json
        try:
            parsed = json.loads(result)
            return extract_ideas_from_result(parsed)
        except Exception:
            # fallback: split lines
            return [{"content": line.strip()} for line in result.split("\n") if line.strip()]
    # 5. If result is a list
    if isinstance(result, list):
        # If list of dicts with 'content', return as is
        if all(isinstance(i, dict) and "content" in i for i in result):
            return result
        # Otherwise, treat as list of strings
        return [{"content": str(idea)} for idea in result]
    # 6. Fallback
    return [{"content": str(result)}]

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
    
    # The agent framework will handle adding user context.
    context_string = base_context_string
    
    result = await idea_agent.arun(
        input=context_string, 
        user_id=user_id
    )
    ideas = extract_ideas_from_result(result)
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
    
    # The agent framework will handle adding user context.
    context_string = base_context_string
    
    # For execution, you can use the same agent or another if needed
    result = await idea_agent.arun(
        input=context_string,
        user_id=user_id
    )
    # The response here might be different, adapt as needed
    return {"execution_result": str(result)}

@router.post("/generate-title", response_model=TitleGenerationResponse)
async def generate_title_for_note(
    request: Request,
    body: TitleGenerationRequest = Body(...)
):
    """
    Generate a title for a given note content.
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found.")
    
    # Use the correct field name from TitleGenerationRequest model
    if not body.content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="content is required.")
        
    try:
        # Use the correct method - generate_title, not arun
        platform = getattr(body, 'platform', 'general')
        title = title_agent.generate_title(
            context=body.content,
            platform=platform
        )
        
        return TitleGenerationResponse(
            success=True,
            title=title,
            message="Title generated successfully",
            titleGenerated=True
        )
        
    except Exception as e:
        print(f"Title generation error: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.post("/classify-type", response_model=TypeClassificationResponse)
async def classify_note_type(
    request: Request,
    body: TypeClassificationRequest = Body(...)
):
    """
    Classify the type of a given note content.
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication failed")
    
    # Use the correct field name from TypeClassificationRequest model
    content = body.content
    note_id = body.noteId if hasattr(body, 'noteId') else None
    platform = body.platform if hasattr(body, 'platform') else "general"
    
    # Validation
    if not content or len(content.strip()) < 5:
        return TypeClassificationResponse(
            success=True,
            type="idea_bank",
            confidence=60,
            reasoning="Content too short for reliable classification",
            message="Defaulted to idea_bank for short content",
            typeGenerated=False
        )
    
    try:
        # If note_id is provided, check existing classification
        if note_id:
            note = await get_note_by_id(note_id, user_id)
            if note and note.get("typeGenerated", False):
                # Type already classified - return existing type
                return TypeClassificationResponse(
                    success=True,
                    type=note.get("type", "idea_bank"),
                    confidence=100,
                    reasoning="Type already classified",
                    message="Type already classified",
                    typeGenerated=True
                )
        
        # Classify the note type
        classification_result = type_classifier_agent.classify_type(content, platform)
        
        # Extract results
        note_type = classification_result.get("type", "idea_bank")
        confidence = classification_result.get("confidence", 60)
        reasoning = classification_result.get("reasoning", "Classified using AI")
        
        # Update note if note_id provided and high confidence
        if note_id and confidence >= 80:
            await update_note(
                note_id,
                {
                    "type": note_type,
                    "typeGenerated": True
                },
                user_id
            )

        return TypeClassificationResponse(
            success=True,
            type=note_type,
            confidence=confidence,
            reasoning=reasoning,
            message="Type classified successfully",
            typeGenerated=True
        )
        
    except Exception as e:
        print(f"Type classification error: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.post("/save-with-title", response_model=SaveWithTitleResponse)
async def save_note_with_automatic_title_and_type(
    request: Request,
    body: SaveWithTitleRequest = Body(...)
):
    """
    Save a note and automatically generate title and classify type if needed.
    
    This endpoint combines note saving with AI-powered title generation and type classification:
    - If titleGenerated is False and content is substantial, generates a title
    - If type is 'idea_bank' and content is substantial, classifies the type
    - Saves the note with the generated title and classified type
    """
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User ID not found.")
    
    if not body.content or len(body.content.strip()) < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Content is required.")
    
    try:
        content = body.content.strip()
        platform = body.platform or "general"
        current_type = body.type or "idea_bank"
        title_generated = body.titleGenerated or False
        
        # Initialize response values
        final_title = "Untitled Note"
        final_type = current_type
        type_generated = False
        
        # 1. Generate title if needed
        should_generate_title = (
            not title_generated and 
            len(content) >= 10
        )
        
        if should_generate_title:
            try:
                title = title_agent.generate_title(
                    context=content,
                    platform=platform
                )
                if title and title.strip() and len(title.strip()) >= 3:
                    final_title = title.strip()
                    title_generated = True
                else:
                    # Fallback title
                    final_title = content[:50] + "..." if len(content) > 50 else content
            except Exception as e:
                print(f"Title generation failed: {e}")
                # Fallback title
                final_title = content[:50] + "..." if len(content) > 50 else content
        
        # 2. Classify type if needed
        should_classify_type = (
            len(content) >= 10 and 
            current_type == "idea_bank"  # Only classify if using default type
        )
        
        if should_classify_type:
            try:
                classification_result = type_classifier_agent.classify_type(content, platform)
                
                classified_type = classification_result.get("type", "idea_bank")
                confidence = classification_result.get("confidence", 60)
                
                # Only use classification if high confidence and not default type
                if confidence >= 70 and classified_type != "idea_bank":
                    final_type = classified_type
                    type_generated = True
                    
            except Exception as e:
                print(f"Type classification failed: {e}")
                # Keep default type
        
        # 3. Create the note with generated title and type
        note_payload = {
            "userId": user_id,
            "content": content,
            "title": final_title,
            "type": final_type,
            "platform": platform,
            "titleGenerated": title_generated,
            "typeGenerated": type_generated,
            "tags": [],
            "important": False,
            "references": []
        }
        
        note_response = await create_note(note_payload)
        
        if not note_response.get("success"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create note: {note_response.get('message', 'Unknown error')}"
            )
        
        # Extract note ID from response
        note_id = (
            note_response.get("data", {}).get("note", {}).get("_id") or
            note_response.get("note", {}).get("_id") or
            note_response.get("data", {}).get("_id") or
            note_response.get("noteId")
        )
        
        return SaveWithTitleResponse(
            success=True,
            noteId=note_id,
            title=final_title,
            type=final_type,
            titleGenerated=title_generated,
            typeGenerated=type_generated,
            message="Note saved successfully with AI enhancements"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Save with title error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save note: {str(e)}"
        ) 