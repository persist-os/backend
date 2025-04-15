from fastapi import APIRouter, HTTPException
from typing import List, Optional
from pydantic import BaseModel

from app.agents.analyze_me import analyze_creator, AnalyzeMeResponse
from app.agents.smart_note import process_note, SmartNotesResponse
from app.agents.analytics import analyze_social_media, ResponseModel

router = APIRouter(prefix="/content", tags=["Content"])

class NoteRequest(BaseModel):
    note: str
    user_id: str

class AnalysisRequest(BaseModel):
    user_id: str
# 
# @router.post("/analyze-note", response_model=SmartNotesResponse)
# async def analyze_note(request: NoteRequest):
    # result = process_note(request.note, request.user_id)
    # return result

@router.post("/analyze-creator", response_model=AnalyzeMeResponse)
async def analyze_creator_route(request: AnalysisRequest):
    result = analyze_creator(request.user_id)
    return result

@router.post("/analyze-social-media", response_model=ResponseModel)
async def analyze_social_media_route(request: AnalysisRequest):
    result = analyze_social_media(request.user_id)
    return result 