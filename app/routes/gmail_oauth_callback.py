import logging
from fastapi.responses import RedirectResponse
import base64
import json
from fastapi import APIRouter, Request, HTTPException
from app.utility.gmail_auth import create_oauth_flow, GMAIL_SCOPES, GMAIL_REDIRECT_URI
from app.convex_toolkit.api.gmail_convex import save_gmail_token, store_gmail_profile
from typing import Any
from app.utility.google_credentials import get_credentials
from app.utility.collision_detection import check_gmail_collision, CollisionDetectionError
from googleapiclient.discovery import build
from urllib.parse import urlparse
import jwt
from app.utility.task_enqueue import enqueue_task
from app.config import FRONTEND_URL

router = APIRouter(tags=["Gmail"])

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

from fastapi import Query

@router.get("/gmail/oauth/callback")
async def gmail_oauth_callback(
    code: str = Query(..., description="OAuth code returned from Gmail"),
    state: str = Query(..., description="Opaque state for CSRF/user tracking"),
    redirect_uri: str = Query(None, description="Redirect URI (optional, for Gmail only)"),
    request: Request = None
):
    """
    Handles Gmail OAuth callback:
    - Exchanges code for tokens
    - Validates required scopes
    - Stores tokens in Convex
    - Fetches and stores Gmail profile data
    Returns clear JSON success or error.
    """
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    redirect_uri = request.query_params.get("redirect_uri")
    
    if not code or not state:
        logger.info("Missing code or state in query params.")
        return {"success": False, "error": "Missing code or state in query params."}
    # Decode state to extract userId
    try:
        state_data = json.loads(base64.b64decode(state).decode())
        user_id = state_data.get("userId")
    except Exception as e:
        logger.exception("Failed to decode state param: %s", str(e))
        return {"success": False, "error": "Invalid state parameter."}
    logger.info("Entered /auth/gmail/callback endpoint for user_id=%s", user_id)
    
    # Log the redirect URI from request if present
    if redirect_uri:
        logger.info(f"Redirect URI from request query params: {redirect_uri}")
        # Log the redirect URI breakdown to help debug encoding/format issues
        parsed_uri = urlparse(redirect_uri)
        logger.info(f"Parsed redirect URI - scheme: {parsed_uri.scheme}, netloc: {parsed_uri.netloc}, path: {parsed_uri.path}")
    
    # Log the configured redirect URI
    logger.info(f"Configured GMAIL_REDIRECT_URI: {GMAIL_REDIRECT_URI}")
    parsed_configured_uri = urlparse(GMAIL_REDIRECT_URI)
    logger.info(f"Parsed configured URI - scheme: {parsed_configured_uri.scheme}, netloc: {parsed_configured_uri.netloc}, path: {parsed_configured_uri.path}")
    
    try:
        # 1. Exchange code for tokens
        flow = create_oauth_flow()
        
        # Log the redirect URI being used in the flow
        logger.info(f"Flow redirect URI before token exchange: {flow.redirect_uri}")
        
        # Log the complete request URL for debugging
        request_url = str(request.url)
        logger.info(f"Complete callback request URL: {request_url}")
        
        # Use redirect_uri from request if provided
        if redirect_uri:
            logger.info(f"Using redirect_uri from request for token exchange: {redirect_uri}")
            flow.redirect_uri = redirect_uri
            
        # Use the flow's redirect_uri which is already set
        flow.fetch_token(code=code)
        credentials = flow.credentials
        logger.info("Successfully exchanged code for tokens for user_id=%s", user_id)
        # 2. Validate required scopes
        if not all(scope in credentials.scopes for scope in GMAIL_SCOPES):
            logger.info("Missing required Gmail scopes for user_id=%s. Provided scopes: %s", user_id, credentials.scopes)
            return {"success": False, "error": "Missing required Gmail scopes"}
        # 3. Store tokens in Convex
        expires_at = int(credentials.expiry.timestamp()) if hasattr(credentials, 'expiry') and credentials.expiry else None
        
        # Extract email from id_token (JWT token) for later use in profile storage
        email = None
        if credentials.id_token:
            try:
                # Decode the JWT token without verification (already verified by Google)
                decoded_token = jwt.decode(credentials.id_token, options={"verify_signature": False})
                email = decoded_token.get("email")
            except Exception as e:
                logger.warning(f"Failed to decode id_token: {str(e)}")
                # Try to extract from profile later if this fails
                
        # Use expires_at as a float for the API (Convex expects a float, not a string)
        expiry_date = float(expires_at) if expires_at else 0.0
        
        # Save token without the email parameter (not accepted by the API)
        try:
            token_result = await save_gmail_token(
                user_id=user_id,
                access_token=credentials.token,
                refresh_token=credentials.refresh_token,
                expiry_date=expiry_date,
                scope=" ".join(credentials.scopes) if hasattr(credentials, 'scopes') else "",
            )
            if not token_result.get('success', True):
                logger.info("Failed to store Gmail token for user_id=%s. Error: %s", user_id, token_result.get('error'))
                return {"success": False, "error": f"Failed to store Gmail token: {token_result.get('error')}"}
        except Exception as e:
            logger.exception("Exception in save_gmail_token for user_id=%s: %s", user_id, str(e))
            return {"success": False, "error": f"Failed to store Gmail token: {str(e)}"}
        logger.info("Successfully stored Gmail token for user_id=%s", user_id)
        
        # 4. Fetch Gmail profile data and check for collision
        try:
            # Build the Gmail service
            gmail_service = build('gmail', 'v1', credentials=credentials)
            
            # Get profile data including message counts
            profile = gmail_service.users().getProfile(userId='me').execute()
            
            # Extract email address for collision check
            profile_email = profile.get('emailAddress')
            if not profile_email:
                logger.error("No email address found in Gmail profile for user_id=%s", user_id)
                return {"success": False, "error": "Could not retrieve email address from Gmail profile"}
            
            # 5. Check for collision before proceeding
            logger.info(f"Checking Gmail collision for email: {profile_email}")
            try:
                await check_gmail_collision(profile_email)
                logger.info(f"No collision detected for Gmail account: {profile_email}")
            except CollisionDetectionError as e:
                logger.warning(f"Gmail collision detected for user_id={user_id}: {str(e)}")
                # Redirect to frontend with collision error
                error_message = str(e).replace(" ", "%20")
                redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings?error=account_already_connected&platform=gmail&message={error_message}&tab=integrations"
                return RedirectResponse(url=redirect_url, status_code=302)
            
            # 6. Store profile data in Convex
            try:
                profile_result = await store_gmail_profile(
                    user_id=user_id,
                    email=profile_email,  # Use profile_email instead of email from JWT
                    messages_total=profile.get('messagesTotal'),
                    threads_total=profile.get('threadsTotal'),
                    history_id=profile.get('historyId')
                )
                if not profile_result.get('success', True):
                    logger.info("Failed to store Gmail profile data for user_id=%s. Error: %s", user_id, profile_result.get('error'))
                    return {"success": False, "error": f"Failed to store Gmail profile data: {profile_result.get('error')}"}
            except Exception as e:
                logger.exception("Exception in store_gmail_profile for user_id=%s: %s", user_id, str(e))
                return {"success": False, "error": f"Failed to store Gmail profile data: {str(e)}"}
            
            logger.info("Successfully stored Gmail profile data for user_id=%s", user_id)
        except Exception as e:
            logger.exception("Failed to fetch or store Gmail profile data: %s", str(e))
            # Continue with the flow even if profile storage fails
        
        # 7. Prepare credentials dict for enqueue_task
        service_creds = get_credentials()
        client_email = getattr(service_creds, "service_account_email", None)
        if not client_email:
            logger.error("Service account email is missing in service credentials.")
            return {"success": False, "error": "Service account email is required but missing."}
        creds_dict = {
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "expires_at": expires_at,
            "token_type": getattr(credentials, 'token_type', None),
            "scope": " ".join(credentials.scopes),
            "client_email": client_email
        }
        # 8. Enqueue background task with logging
        logger.info(f"Enqueuing Gmail background task for user_id={user_id} with credentials keys: {list(creds_dict.keys())}")
        enqueue_result = enqueue_task(user_id=user_id, platform="gmail")
        task_name = getattr(enqueue_result, 'name', None)
        logger.info(f"Enqueue result: {enqueue_result!r}")
        if task_name:
            logger.info(f"Cloud Task successfully enqueued with name: {task_name}")
        else:
            logger.warning("Cloud Task enqueued, but no task name found in response.")
        # 9. Return success redirect
        logger.info("Gmail OAuth flow and enqueue completed successfully for user_id=%s", user_id)
        # Redirect to frontend/settings integrations tab on success
        redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings?success=gmail_connected&tab=integrations"
        return RedirectResponse(url=redirect_url, status_code=302)
    except Exception as e:
        logger.exception("Exception in /auth/gmail/callback for user_id=%s: %s", user_id, str(e))
        return {"success": False, "error": str(e)}
