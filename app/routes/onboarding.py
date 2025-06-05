"""
Onboarding Router - Handles HTTP endpoints for the onboarding flow.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.agents.onboarding import (
    handle_onboarding_message,
    OnboardingResponse,
    onboarding_manager
)
from app.auth.auth_service import auth_service

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])

# Reuse the existing auth service
get_current_user = auth_service.authenticate_request

class OnboardingRequest(BaseModel):
    message: str
    session_id: Optional[str] = None

@router.post("/respond", response_model=OnboardingResponse)
async def respond_to_onboarding(
    request: Request,
    onboarding_request: OnboardingRequest
) -> OnboardingResponse:
    """
    Handle a user message in the onboarding flow.
    
    - **message**: The user's message
    - **session_id**: Optional session ID to continue an existing conversation
    
    Returns the agent's response and session status.
    """
    try:
        # Authenticate the request using the existing auth service
        user_id = await get_current_user(request)
        
        # Process the message through the onboarding flow
        response = await handle_onboarding_message(
            user_id=user_id,
            message=onboarding_request.message,
            session_id=onboarding_request.session_id
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logging.error(f"Error in respond_to_onboarding: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing your message. Please try again."
        )

@router.get("/status")
async def get_onboarding_status(
    request: Request,
    session_id: str
) -> Dict[str, Any]:
    """
    Get the status of an onboarding session.
    
    - **session_id**: The session ID to check
    
    Returns the current status and metadata for the session.
    """
    try:
        # Authenticate the request using the existing auth service
        user_id = await get_current_user(request)
        
        # Get the session from the onboarding manager
        session = onboarding_manager.sessions.get(session_id)
        
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found"
            )
            
        # Verify the session belongs to the current user
        if session.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this session"
            )
            
        return {
            "session_id": session.session_id,
            "status": session.status.value,
            "metadata": session.metadata,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get session status: {str(e)}"
        )
