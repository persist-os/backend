from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from pydantic import BaseModel
from app.agents.analyze_me import create_analyze_me_agent, AnalyzeMeResponse
from app.agents.smart_note import (
    process_note,
    SmartNotesResponse,
    create_categorization_agent,
    create_platform_optimization_agent,
    create_production_planning_agent,
    create_monetization_agent,
    create_references_agent
)
from app.utility import load_prompt
from app.convex_toolkit import ConvexToolkit

router = APIRouter(prefix="/content", tags=["Content"])

class NoteRequest(BaseModel):
    note: str
    user_id: str

class AnalysisRequest(BaseModel):
    user_id: str

@router.post("/analyze-note", response_model=SmartNotesResponse)
async def analyze_note(request: NoteRequest):
    try:
        # Get user data from Convex
        convex_toolkit = ConvexToolkit()
        user_data = convex_toolkit.get_creator_by_id(request.user_id)
        
        # Load prompts
        prompts = {}
        required_prompts = [
            'instructions',
            'description',
            'categorization_analysis_instructions',
            'platform_optimization_instructions',
            'production_planning_instructions',
            'monetization_growth_instructions',
            'references_instructions'
        ]
        
        for prompt_name in required_prompts:
            prompts[prompt_name] = load_prompt(f"smart_note/{prompt_name}")
        
        # Process the note using the smart note system
        result = process_note(request.note, user_data, prompts)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/analyze-creator", response_model=AnalyzeMeResponse)
async def analyze_creator(request: AnalysisRequest):
    try:
        # Get user data and analytics from Convex
        convex_toolkit = ConvexToolkit()
        user_info = convex_toolkit.get_creator_by_id(request.user_id)
        user_analytics = convex_toolkit.get_creator_analytics(request.user_id)
        
        # Load prompts
        prompts = {}
        required_prompts = ['description', 'instructions']
        for prompt_name in required_prompts:
            prompts[prompt_name] = load_prompt(f"analyze_me/{prompt_name}")
        
        # Create and run the analyze me agent
        agent = create_analyze_me_agent(prompts, user_info, user_analytics)
        message = f"Analyze me please, return json: User Info: {user_info} User Analytics: {user_analytics}"
        
        result = agent.run(message=message)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) 