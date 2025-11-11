from fastapi import APIRouter, HTTPException, Depends, Body, Request, status
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.utility.gmail_auth import (
    get_auth_url,
    get_credentials_from_tokens,
    build_gmail_service
)
from app.convex_toolkit.api.gmail_convex import store_all_gmail_data
from app.gmail_toolkit.core import GmailToolkit
from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
from app.gmail_toolkit.email_sender import send_gmail_message
from app.models.gmail import EmailMessage, EmailResponse
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis
from app.models.gmail import EmailDraftRequest, EmailDraftResponse
from app.convex_toolkit.api.smart_note_convex import update_note
from app.utility.email_draft_formatter import format_email_draft_content

router = APIRouter(prefix="/gmail", tags=["Gmail"])

gmail_toolkit = GmailToolkit()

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

class InboxAnalysisRequest(BaseModel):
    user_id: str
    max_results: int = 20

class TaskPayload(BaseModel):
    user_id: str = Field(..., description="User ID must be a valid identifier, not 'string'")
    max_messages: int = Field(100, description="Maximum number of messages to fetch")
    max_threads: int = Field(100, description="Maximum number of threads to fetch")
    
    @property
    def is_valid_user_id(self) -> bool:
        """Check if the user_id is valid and not a placeholder."""
        return self.user_id and self.user_id.strip() != "string"

@router.get("/auth", response_model=AuthResponse)
async def get_gmail_auth_url(request: Request):
    """
    Get the Gmail OAuth2 authorization URL with user_id encoded in state.
    """
    user_id = get_user_id(request)
    logger.info(f"Getting Gmail OAuth authorization URL for user_id={user_id}")
    try:
        auth_url = get_auth_url(user_id=user_id)
        logger.info(f"Successfully generated Gmail auth URL for user_id={user_id}")
        return AuthResponse(auth_url=auth_url)
    except Exception as e:
        logger.error(f"Error generating Gmail auth URL for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/full-profile-collect")
async def collect_gmail_data(payload: TaskPayload, request: Request):
    """
    Collect the full Gmail profile for a user including account info, messages, and threads.
    This data is stored in Convex for further processing and analysis.
    
    Args:
        payload: Contains user_id and optional parameters for limiting results
        
    Returns:
        JSON response with operation status
    """
    # Validate user_id first to make sure it's not a placeholder or empty
    if not payload.is_valid_user_id:
        logger.error(f"Invalid user_id provided: {payload.user_id}")
        return {"status": "error", "error": "Invalid user_id provided. Must be a valid identifier, not 'string'."}
    
    logger.info(f"Starting Gmail data collection for user_id={payload.user_id}, max_messages={payload.max_messages}, max_threads={payload.max_threads}")
    try:
        # Get and validate tokens using the new token handler
        normalized_tokens, error_msg = await get_validated_gmail_tokens(payload.user_id)
        if error_msg:
            logger.error(f"Token validation failed for user_id={payload.user_id}: {error_msg}")
            return {"status": "error", "error": error_msg}
        
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={payload.user_id}")
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        
        # Build Gmail service
        logger.info(f"Building Gmail service for user_id={payload.user_id}")
        service = build_gmail_service(credentials)
        
        # Get user account profile
        logger.info(f"Fetching user profile for user_id={payload.user_id}")
        account = service.users().getProfile(userId='me').execute()
        logger.info(f"Retrieved profile for email: {account.get('emailAddress')}, messages total: {account.get('messagesTotal')}")
        
        # Ensure the account has an 'email' field since Convex requires it
        if 'emailAddress' in account and 'email' not in account:
            account['email'] = account['emailAddress']
            logger.info(f"Mapped emailAddress to email field for Convex compatibility")
        
        # Fetch messages
        logger.info(f"Fetching {payload.max_messages} emails for user_id={payload.user_id}")
        messages = await gmail_toolkit.get_emails(
            user_id=payload.user_id, 
            max_results=payload.max_messages
        )
        if isinstance(messages, str) and messages.startswith("Error"):
            logger.error(f"Failed to fetch emails: {messages}")
            return {"status": "error", "error": messages}
        logger.info(f"Successfully retrieved {len(messages)} messages")
        
        # Fetch threads
        logger.info(f"Fetching {payload.max_threads} threads for user_id={payload.user_id}")
        threads = await gmail_toolkit.get_threads(
            user_id=payload.user_id, 
            max_results=payload.max_threads
        )
        if isinstance(threads, str) and threads.startswith("Error"):
            logger.error(f"Failed to fetch threads: {threads}")
            return {"status": "error", "error": threads}
        logger.info(f"Successfully retrieved {len(threads)} threads")
        
        # Store all data in Convex via a single endpoint
        logger.info(f"Storing Gmail data in Convex for user_id={payload.user_id}")
        store_result = await store_all_gmail_data(
            user_id=payload.user_id,
            account=account,
            messages=messages,
            threads=threads,
            categories=None  # No categorization in basic data collection
        )
        if not store_result.get('success', True):
            logger.error(f"Failed to store Gmail data: {store_result.get('error')}")
            return {
                "status": "error", 
                "error": f"Failed to store Gmail data: {store_result.get('error')}"
            }
        
        logger.info(f"Successfully completed Gmail data collection for user_id={payload.user_id}")
        return {
            "status": "complete",
            "data": {
                "account_email": account.get('emailAddress'),
                "messages_count": len(messages),
                "threads_count": len(threads)
            }
        }
        
    except Exception as e:
        logger.exception(f"Exception during Gmail data collection for user_id={payload.user_id}: {str(e)}")
        return {"status": "error", "error": str(e)}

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


@router.post("/drafts/create-with-note", response_model=EmailDraftResponse)
async def create_email_draft_with_smart_note(
    request: EmailDraftRequest,
    http_request: Request
):
    """
    Create a Gmail draft and corresponding smart note.
    
    Creates both a Gmail draft using the Gmail API and a smart note in Convex 
    with type="email_draft" that stores the draft content and metadata.
    """
    user_id = get_user_id(http_request)
    
    logger.info(f"Creating email draft for user_id={user_id} to {request.to}, subject: {request.subject}")
    
    try:
        # Get and validate Gmail tokens
        normalized_tokens, error_msg = await get_validated_gmail_tokens(user_id)
        if error_msg:
            logger.error(f"Token validation failed for user_id={user_id}: {error_msg}")
            return EmailDraftResponse(
                success=False,
                error=f"Gmail authentication failed: {error_msg}"
            )
        
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={user_id}")
        credentials = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        
        # Build Gmail service
        logger.info(f"Building Gmail service for user_id={user_id}")
        service = build_gmail_service(credentials)
        
        # Create MIME message with HTML body
        logger.info(f"Creating MIME message: to={request.to}, subject={request.subject}")
        message = MIMEMultipart('alternative')
        message['To'] = request.to
        message['Subject'] = request.subject
        
        # Add HTML body
        html_part = MIMEText(request.body, 'html')
        message.attach(html_part)
        
        # Check for valid thread ID (not None, empty, or placeholder)
        valid_thread_id = (
            request.thread_id and 
            request.thread_id.strip() and 
            request.thread_id.strip().lower() not in ['string', 'null', 'none']
        )
        
        if valid_thread_id:
            logger.info(f"Creating reply draft for thread: {request.thread_id}")
        else:
            logger.info("Creating new draft (no thread reference)")
        
        # Encode message for Gmail API
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        
        # Create Gmail draft
        logger.info("Creating Gmail draft via API")
        draft_body = {
            'message': {
                'raw': raw_message
            }
        }
        
        # Only add threadId if we have a valid thread ID
        if valid_thread_id:
            draft_body['message']['threadId'] = request.thread_id.strip()
        
        draft_result = service.users().drafts().create(
            userId='me',
            body=draft_body
        ).execute()
        
        gmail_draft_id = draft_result['id']
        gmail_message_id = draft_result['message']['id']
        
        logger.info(f"Gmail draft created successfully: draft_id={gmail_draft_id}, message_id={gmail_message_id}")
        
        # Format smart note content with draft metadata
        note_content = format_email_draft_content(
            to=request.to,
            subject=request.subject,
            html_body=request.body,
            draft_id=gmail_draft_id,
            thread_id=request.thread_id.strip() if valid_thread_id else None
        )
        
        # Create smart note title
        note_title = f"Email Draft: {request.subject}"
        if len(note_title) > 100:  # Truncate long subjects
            note_title = note_title[:97] + "..."
        
        # Prepare tags
        tags = ["draft"]
        if request.partnership_context:
            tags.append("partnership")
            brand_name = request.partnership_context.get("brandName")
            if brand_name:
                tags.append(brand_name.lower())
        
        # Create smart note using existing Convex integration
        logger.info(f"Creating smart note for draft: {note_title}")
        note_result = await update_note(
            note_id=None,  # Create new note
            updates={
                "title": note_title,
                "content": note_content,
                "type": "email_draft",
                "platform": "gmail",
                "tags": tags
            },
            user_id=user_id
        )
        
        if not note_result.get("success"):
            # Gmail draft was created but smart note failed - log warning but don't fail completely
            logger.warning(f"Gmail draft created but smart note creation failed: {note_result.get('error')}")
            return EmailDraftResponse(
                success=False,
                error=f"Gmail draft created but note creation failed: {note_result.get('error')}",
                data={
                    "gmail_draft_id": gmail_draft_id,
                    "draft_url": f"https://mail.google.com/mail/u/0/#drafts/{gmail_draft_id}"
                }
            )
        
        smart_note_id = note_result.get("noteId")
        
        logger.info(f"Successfully created draft and note: draft_id={gmail_draft_id}, note_id={smart_note_id}")
        
        return EmailDraftResponse(
            success=True,
            data={
                "smart_note_id": smart_note_id,
                "gmail_draft_id": gmail_draft_id,
                "gmail_message_id": gmail_message_id,
                "draft_url": f"https://mail.google.com/mail/u/0/#drafts/{gmail_draft_id}",
                "note_title": note_title,
                "tags": tags
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Unexpected error creating email draft for user_id={user_id}: {str(e)}")
        return EmailDraftResponse(
            success=False,
            error=f"Failed to create email draft: {str(e)}"
        )
