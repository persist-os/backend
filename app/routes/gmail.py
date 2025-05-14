from fastapi import APIRouter, HTTPException, Depends, Body, Request
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging
from app.utility.gmail_auth import (
    get_auth_url,
    get_credentials_from_tokens,
    build_gmail_service
)
from app.convex_toolkit.api.gmail_convex import get_gmail_token, store_all_gmail_data
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.gmail_toolkit.core import GmailToolkit
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis

router = APIRouter(prefix="/gmail", tags=["Gmail"])

gmail_toolkit = GmailToolkit()

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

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
    user_id: str = Field(..., description="User ID must be a valid identifier, not 'string'")
    max_messages: int = Field(100, description="Maximum number of messages to fetch")
    max_threads: int = Field(50, description="Maximum number of threads to fetch")
    
    @property
    def is_valid_user_id(self) -> bool:
        """Check if the user_id is valid and not a placeholder."""
        return self.user_id and self.user_id.strip() != "string"

@router.get("/auth", response_model=AuthResponse)
async def get_gmail_auth_url():
    """
    Get the Gmail OAuth2 authorization URL.
    """
    logger.info("Getting Gmail OAuth authorization URL")
    try:
        auth_url = get_auth_url()
        logger.info("Successfully generated Gmail auth URL")
        return AuthResponse(auth_url=auth_url)
    except Exception as e:
        logger.error(f"Error generating Gmail auth URL: {str(e)}")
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
        # Get tokens from Convex
        logger.info(f"Fetching Gmail tokens from Convex for user_id={payload.user_id}")
        tokens_result = await get_gmail_token(payload.user_id)
        if not tokens_result.get('success', True) or not tokens_result.get('data'):
            logger.error(f"No Gmail credentials found in Convex for user_id={payload.user_id}")
            return {"status": "error", "error": "No Gmail credentials found in Convex. User may need to authorize Gmail access first."}
        tokens = tokens_result['data']
        logger.info(f"Raw tokens fetched from Convex: {tokens}")
        # Convex returns tokens as 'token' inside 'data', so extract if present
        if 'token' in tokens:
            tokens = tokens['token']
            logger.info(f"Extracted 'token' subfield from Convex response: {tokens}")
        # Normalize Convex keys (camelCase) to expected snake_case
        normalized_tokens = {
            'access_token': tokens.get('access_token') or tokens.get('accessToken'),
            'refresh_token': tokens.get('refresh_token') or tokens.get('refreshToken'),
            'expiry_date': tokens.get('expiry_date') or tokens.get('expiryDate'),
            'scope': tokens.get('scope', ''),
            'token_type': tokens.get('token_type') or tokens.get('tokenType', 'Bearer'),
        }
        if not normalized_tokens['access_token'] or not normalized_tokens['refresh_token']:
            logger.error(f"Token data missing required keys: {normalized_tokens}")
            return {"status": "error", "error": "Gmail token data missing required fields from Convex. User may need to re-authorize Gmail access."}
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
        
        # Fix format for threads and messages before sending to Convex
        # Ensure each thread has resourceId at the top level, not inside data
        formatted_threads = []
        for thread in threads:
            if isinstance(thread, dict):
                thread_data = thread.copy()
                # Extract resourceId from thread structure
                if 'thread_id' in thread_data:
                    thread_data['resourceId'] = thread_data['thread_id']
                elif 'id' in thread_data:
                    thread_data['resourceId'] = thread_data['id']
                # Add top-level resourceType
                thread_data['resourceType'] = 'thread'
                formatted_threads.append(thread_data)
            else:
                logger.warning(f"Skipping invalid thread item: {thread}")
                
        # Do the same for messages
        formatted_messages = []
        for msg in messages:
            if isinstance(msg, dict):
                msg_data = msg.copy()
                # Extract resourceId from message structure
                if 'id' in msg_data:
                    msg_data['resourceId'] = msg_data['id']
                # Add top-level resourceType
                msg_data['resourceType'] = 'message'
                formatted_messages.append(msg_data)
            else:
                logger.warning(f"Skipping invalid message item: {msg}")
                
        # Log the structure of the first thread and message
        if formatted_threads:
            logger.info(f"First formatted thread keys: {list(formatted_threads[0].keys())}")
        if formatted_messages:
            logger.info(f"First formatted message keys: {list(formatted_messages[0].keys())}")
                
        # Store all data in Convex via a single endpoint
        logger.info(f"Storing Gmail data in Convex for user_id={payload.user_id}")
        store_result = await store_all_gmail_data(
            user_id=payload.user_id,
            account=account,
            messages=formatted_messages,
            threads=formatted_threads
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
async def test_gmail_connection(user_id: str):
    """
    Test the Gmail connection by fetching the user's profile.
    """
    logger.info(f"Testing Gmail connection for user_id={user_id}")
    try:
        # Get tokens from Convex
        logger.info(f"Fetching Gmail tokens from Convex for user_id={user_id}")
        tokens = await convex_toolkit.get_gmail_tokens(user_id)
        if not tokens:
            logger.error(f"No Gmail credentials found in Convex for user_id={user_id}")
            raise HTTPException(status_code=401, detail="No Gmail credentials found in Convex")
        
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={user_id}")
        credentials = get_credentials_from_tokens(
            access_token=tokens['access_token'],
            refresh_token=tokens['refresh_token']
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
async def send_email(user_id: str, message: EmailMessage):
    """
    Send an email using Gmail API.
    """
    logger.info(f"Sending email from user_id={user_id} to {message.to}, subject: {message.subject}")
    try:
        # Get tokens from Convex
        logger.info(f"Fetching Gmail tokens from Convex for user_id={user_id}")
        tokens = await convex_toolkit.get_gmail_tokens(user_id)
        if not tokens:
            logger.error(f"No Gmail credentials found in Convex for user_id={user_id}")
            raise HTTPException(status_code=401, detail="No Gmail credentials found in Convex")
        
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={user_id}")
        credentials = get_credentials_from_tokens(
            access_token=tokens['access_token'],
            refresh_token=tokens['refresh_token']
        )
        
        # Build Gmail service
        logger.info(f"Building Gmail service for user_id={user_id}")
        service = build_gmail_service(credentials)
        
        # Create message
        logger.info(f"Creating email message: to={message.to}, subject={message.subject}, is_html={message.is_html}")
        mime_message = MIMEMultipart()
        mime_message['to'] = message.to
        mime_message['subject'] = message.subject
        
        # Add body
        if message.is_html:
            mime_message.attach(MIMEText(message.body, 'html'))
        else:
            mime_message.attach(MIMEText(message.body, 'plain'))
        
        # Encode message
        logger.info("Encoding email message")
        raw_message = base64.urlsafe_b64encode(mime_message.as_bytes()).decode()
        
        # Send message
        logger.info("Sending email via Gmail API")
        sent_message = service.users().messages().send(
            userId='me',
            body={'raw': raw_message}
        ).execute()
        
        logger.info(f"Email sent successfully: message_id={sent_message['id']}, thread_id={sent_message['threadId']}")
        return EmailResponse(
            id=sent_message['id'],
            thread_id=sent_message['threadId'],
            label_ids=sent_message['labelIds']
        )
    except Exception as e:
        logger.exception(f"Error sending email for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
