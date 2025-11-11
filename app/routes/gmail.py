from fastapi import APIRouter, HTTPException, Request, status, Query
from pydantic import BaseModel
from typing import Optional
import logging
from app.utility.gmail_auth import (
    get_auth_url,
    get_credentials_from_tokens,
    build_gmail_service
)
from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
from app.gmail_toolkit.email_sender import send_gmail_message
from app.models.gmail import EmailMessage, EmailResponse

router = APIRouter(prefix="/gmail", tags=["Gmail"])

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def get_user_id(request: Request) -> str:
    """Extract user ID from request state with proper error handling."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id

class AuthResponse(BaseModel):
    auth_url: str


@router.get("/auth", response_model=AuthResponse)
async def get_gmail_auth_url(request: Request, return_url: Optional[str] = Query(None, description="URL to redirect to after successful OAuth")):
    """
    Get the Gmail OAuth2 authorization URL with user_id and return_url encoded in state.
    
    Args:
        return_url: Optional URL to redirect to after successful OAuth (from query param)
    """
    user_id = get_user_id(request)
    logger.info(f"Getting Gmail OAuth authorization URL for user_id={user_id}, return_url={return_url}")
    try:
        auth_url = get_auth_url(user_id=user_id, return_url=return_url)
        logger.info(f"Successfully generated Gmail auth URL for user_id={user_id}")
        return AuthResponse(auth_url=auth_url)
    except Exception as e:
        logger.error(f"Error generating Gmail auth URL for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))



@router.get("/test")
async def test_gmail_connection(request: Request):
    """
    Test the Gmail connection by fetching the user's profile.
    """
    user_id = get_user_id(request)
    logger.info(f"Testing Gmail connection for user_id={user_id}")
    try:
        # Get and validate tokens using the new token handler
        normalized_tokens, error_msg = await get_validated_gmail_tokens(user_id)
        if error_msg:
            logger.error(f"Token validation failed for user_id={user_id}: {error_msg}")
            raise HTTPException(status_code=401, detail=error_msg)
        
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={user_id}")
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        
        # Build Gmail service
        logger.info(f"Building Gmail service for user_id={user_id}")
        service = build_gmail_service(credentials)
        
        # Get user profile
        logger.info(f"Fetching user profile for user_id={user_id}")
        profile = service.users().getProfile(userId='me').execute()
        logger.info(f"Gmail connection successful for {profile['emailAddress']}, messages total: {profile['messagesTotal']}")
        
        return {
            "success": True,
            "email": profile['emailAddress'],
            "messages_total": profile['messagesTotal']
        }
    except Exception as e:
        logger.exception(f"Error testing Gmail connection for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send", response_model=EmailResponse)
async def send_email(message: EmailMessage, request: Request):
    """
    Send an email using Gmail API.
    """
    user_id = get_user_id(request)
    logger.info(f"Sending email from user_id={user_id} to {message.to}, subject: {message.subject}")
    
    try:
        # Use the new modular email sender
        result = await send_gmail_message(user_id, message)
        
        if result["success"]:
            return EmailResponse(**result["data"])
        else:
            status_code = result.get("status_code", 500)
            raise HTTPException(status_code=status_code, detail=result["error"])
            
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Unexpected error sending email for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


