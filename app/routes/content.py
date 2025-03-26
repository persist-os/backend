from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from pydantic import BaseModel, ValidationError
from app.agents.analyze_me import analyze_creator, AnalyzeMeResponse
from app.agents.smart_note import process_note, SmartNotesResponse
from app.agents.analytics import analyze_social_media, ResponseModel
from app.convex_toolkit import ConvexToolkit
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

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
        
        # Process the note using the smart note system
        result = process_note(request.note, user_data)
        return result
    except Exception as e:
        logger.error(f"Error in analyze_note: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/analyze-creator", response_model=AnalyzeMeResponse)
async def analyze_creator_route(request: AnalysisRequest):
    try:
        logger.info(f"Starting analyze_creator for user_id: {request.user_id}")
        
        # Get user data and analytics from Convex
        convex_toolkit = ConvexToolkit()
        user_info = convex_toolkit.get_creator_by_id(request.user_id)
        user_analytics = convex_toolkit.get_creator_analytics(request.user_id)
        
        logger.info(f"Retrieved user info: {user_info}")
        logger.info(f"Retrieved user analytics: {user_analytics}")
        
        try:
            result = analyze_creator(user_info, user_analytics)
            logger.info(f"Analysis complete: {result}")
            return result
        except ValidationError as ve:
            logger.error(f"Validation error in analysis response: {str(ve)}")
            raise HTTPException(
                status_code=500,
                detail=f"Invalid response format from analysis: {str(ve)}"
            )
        except Exception as e:
            logger.error(f"Error running analysis: {str(e)}")
            raise HTTPException(
                status_code=500,
                detail=f"Error running analysis: {str(e)}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in analyze_creator: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error: {str(e)}"
        )

@router.post("/analyze-social-media", response_model=ResponseModel)
async def analyze_social_media_route(request: AnalysisRequest):
    try:
        logger.info(f"Starting social media analysis for user_id: {request.user_id}")
        
        # Get user analytics from Convex
        convex_toolkit = ConvexToolkit()
        user_analytics = convex_toolkit.get_creator_analytics(request.user_id)
        
        logger.info(f"Retrieved user analytics: {user_analytics}")
        
        try:
            result = analyze_social_media(user_analytics)
            logger.info(f"Social media analysis complete: {result}")
            return result
        except ValidationError as ve:
            logger.error(f"Validation error in social media analysis response: {str(ve)}")
            raise HTTPException(
                status_code=500,
                detail=f"Invalid response format from social media analysis: {str(ve)}"
            )
        except Exception as e:
            logger.error(f"Error running social media analysis: {str(e)}")
            raise HTTPException(
                status_code=500,
                detail=f"Error running social media analysis: {str(e)}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in social media analysis: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error: {str(e)}"
        ) 