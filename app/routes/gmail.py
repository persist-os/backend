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

@router.get("/messages")
async def list_messages(
    user_id: str,
    max_results: int = 10,
    label_ids: List[str] = None,
    query: str = None
):
    """
    List messages from the user's mailbox.
    """
    result = gmail_toolkit.fetch_emails(user_id, max_results=max_results, label_ids=label_ids, query=query)
    if result and isinstance(result, list) and 'error' in result[0]:
        raise HTTPException(status_code=500, detail=result[0]['error'])
    return result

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

@router.get("/labels")
async def list_labels(user_id: str):
    """
    List all labels in the user's mailbox.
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
        
        # Get labels
        results = service.users().labels().list(userId='me').execute()
        labels = results.get('labels', [])
        
        return labels
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/message/{message_id}")
async def get_message(user_id: str, message_id: str):
    """
    Get a specific message by ID.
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
        
        # Get message
        message = service.users().messages().get(
            userId='me',
            id=message_id,
            format='full'
        ).execute()
        
        # Extract headers
        headers = message['payload']['headers']
        subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), '')
        from_email = next((h['value'] for h in headers if h['name'].lower() == 'from'), '')
        to_email = next((h['value'] for h in headers if h['name'].lower() == 'to'), '')
        
        # Get message body
        body = ''
        if 'parts' in message['payload']:
            for part in message['payload']['parts']:
                if part['mimeType'] == 'text/plain':
                    body = base64.urlsafe_b64decode(part['body']['data']).decode()
                    break
        elif 'body' in message['payload'] and 'data' in message['payload']['body']:
            body = base64.urlsafe_b64decode(message['payload']['body']['data']).decode()
        
        return {
            'id': message['id'],
            'thread_id': message['threadId'],
            'subject': subject,
            'from': from_email,
            'to': to_email,
            'body': body,
            'label_ids': message['labelIds']
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/analyze-inbox", response_model=InboxAnalysis)
async def analyze_inbox(request: InboxAnalysisRequest = Body(...)):
    """
    Analyze a user's Gmail inbox using the agentic workflow.
    """
    try:
        emails = gmail_toolkit.fetch_emails(user_id=request.user_id, max_results=request.max_results)
        if not emails or (isinstance(emails, list) and 'error' in emails[0]):
            raise HTTPException(status_code=500, detail=f"Failed to fetch emails: {emails[0]['error'] if emails and 'error' in emails[0] else 'Unknown error'}")
        prompts = load_gmail_prompts()
        agent = create_gmail_agent(prompts)
        # Run the agent (synchronously for now)
        result = agent.run(
            f"Analyze these emails and provide a summary and suggested actions: {emails}",
            stream=False,
        )
        # If agent returns a RunResponse, extract content
        if hasattr(result, 'content'):
            return result.content
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gmail agent analysis failed: {str(e)}") 