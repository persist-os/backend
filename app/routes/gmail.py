from fastapi import APIRouter, HTTPException, Depends, Body, Request
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from app.utility.gmail_auth import (
    get_auth_url,
    get_credentials_from_tokens,
    build_gmail_service
)
from app.convex_toolkit import ConvexToolkit
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.gmail_toolkit.core import GmailToolkit
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis

router = APIRouter(prefix="/gmail", tags=["gmail"])
convex_toolkit = ConvexToolkit()
gmail_toolkit = GmailToolkit()

class AuthResponse(BaseModel):
    auth_url: str

class EmailMessage(BaseModel):
    to: str
    subject: str
    body: str
    is_html: bool = False

class EmailResponse(BaseModel):
    id: str
    thread_id: str
    label_ids: List[str]

class InboxAnalysisRequest(BaseModel):
    user_id: str
    max_results: int = 20

class TaskPayload(BaseModel):
    user_id: str
    max_messages: int = 100
    max_threads: int = 50

@router.get("/auth", response_model=AuthResponse)
async def get_gmail_auth_url():
    """
    Get the Gmail OAuth2 authorization URL.
    """
    try:
        auth_url = get_auth_url()
        return AuthResponse(auth_url=auth_url)
    except Exception as e:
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
    try:
        # Get tokens from Convex
        tokens = await convex_toolkit.get_gmail_tokens(payload.user_id)
        if not tokens:
            return {"status": "error", "error": "No Gmail credentials found in Convex"}
        
        # Create credentials from tokens
        credentials = get_credentials_from_tokens(
            access_token=tokens['access_token'],
            refresh_token=tokens['refresh_token']
        )
        
        # Build Gmail service
        service = build_gmail_service(credentials)
        
        # Get user account profile
        account = service.users().getProfile(userId='me').execute()
        
        # Fetch messages
        messages = gmail_toolkit.fetch_emails(
            user_id=payload.user_id, 
            max_results=payload.max_messages
        )
        if isinstance(messages, str) and messages.startswith("Error"):
            return {"status": "error", "error": messages}
        
        # Fetch threads
        threads = gmail_toolkit.fetch_threads(
            user_id=payload.user_id, 
            max_results=payload.max_threads
        )
        if isinstance(threads, str) and threads.startswith("Error"):
            return {"status": "error", "error": threads}
        
        # Store all data in Convex via a single endpoint
        store_result = convex_toolkit.store_all_gmail_data(
            user_id=payload.user_id,
            account=account,
            messages=messages,
            threads=threads
        )
        
        # Check if the response indicates an error (it returns a string)
        if isinstance(store_result, str) and store_result.startswith("Error"):
            return {
                "status": "error", 
                "error": f"Failed to store Gmail data: {store_result}"
            }
            
        return {
            "status": "complete",
            "data": {
                "account_email": account.get('emailAddress'),
                "messages_count": len(messages),
                "threads_count": len(threads)
            }
        }
        
    except Exception as e:
        return {"status": "error", "error": str(e)}

@router.get("/test")
async def test_gmail_connection(user_id: str):
    """
    Test the Gmail connection by fetching the user's profile.
    """
    try:
        # Get tokens from Convex
        tokens = await convex_toolkit.get_gmail_tokens(user_id)
        if not tokens:
            raise HTTPException(status_code=401, detail="No Gmail credentials found in Convex")
        
        # Create credentials from tokens
        credentials = get_credentials_from_tokens(
            access_token=tokens['access_token'],
            refresh_token=tokens['refresh_token']
        )
        
        # Build Gmail service
        service = build_gmail_service(credentials)
        
        # Get user profile
        profile = service.users().getProfile(userId='me').execute()
        
        return {
            "success": True,
            "email": profile['emailAddress'],
            "messages_total": profile['messagesTotal']
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send", response_model=EmailResponse)
async def send_email(user_id: str, message: EmailMessage):
    """
    Send an email using Gmail API.
    """
    try:
        tokens = await convex_toolkit.get_gmail_tokens(user_id)
        if not tokens:
            raise HTTPException(status_code=401, detail="No Gmail credentials found in Convex")
        
        credentials = get_credentials_from_tokens(
            access_token=tokens['access_token'],
            refresh_token=tokens['refresh_token']
        )
        service = build_gmail_service(credentials)
        
        # Create message
        mime_message = MIMEMultipart()
        mime_message['to'] = message.to
        mime_message['subject'] = message.subject
        
        # Add body
        if message.is_html:
            mime_message.attach(MIMEText(message.body, 'html'))
        else:
            mime_message.attach(MIMEText(message.body, 'plain'))
        
        # Encode message
        raw_message = base64.urlsafe_b64encode(mime_message.as_bytes()).decode()
        
        # Send message
        sent_message = service.users().messages().send(
            userId='me',
            body={'raw': raw_message}
        ).execute()
        
        return EmailResponse(
            id=sent_message['id'],
            thread_id=sent_message['threadId'],
            label_ids=sent_message['labelIds']
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
