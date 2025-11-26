import logging
from fastapi.responses import RedirectResponse
import base64
import json
from fastapi import APIRouter, Request, HTTPException
from app.utility.gmail_auth import create_oauth_flow, GMAIL_SCOPES, GMAIL_REDIRECT_URI
from app.convex_toolkit.api.gmail_convex import save_gmail_token, store_gmail_profile
from typing import Any
from app.utility.google_credentials import get_credentials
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
    # Decode state to extract userId and returnUrl
    try:
        state_data = json.loads(base64.b64decode(state).decode())
        user_id = state_data.get("userId")
        return_url = state_data.get("returnUrl")
    except Exception as e:
        logger.exception("Failed to decode state param: %s", str(e))
        return {"success": False, "error": "Invalid state parameter."}
    logger.info("Entered /auth/gmail/callback endpoint for user_id=%s, return_url=%s", user_id, return_url)
    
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
            
        # Exchange code for tokens with scope mismatch error handling
        # CRITICAL: Google OAuth rejects token exchange if scopes in authorization URL
        # don't match scopes in token exchange. This can happen if:
        # 1. include_granted_scopes was used (now removed)
        # 2. User previously granted different scopes
        # 3. OAuth client configuration changed
        try:
            flow.fetch_token(code=code)
        except Exception as token_error:
            error_str = str(token_error)
            # Check for scope mismatch error from oauthlib
            if "Scope has changed" in error_str or "scope" in error_str.lower():
                logger.error(f"Scope mismatch error for user_id={user_id}: {error_str}")
                logger.error(f"Expected scopes: {GMAIL_SCOPES}")
                logger.error(f"Error details: {token_error}")
                return {
                    "success": False,
                    "error": "OAuth scope mismatch detected. Please disconnect and reconnect your Gmail account. If the issue persists, contact support."
                }
            # Re-raise other errors
            raise
        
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
            if not token_result.success:
                logger.info("Failed to store Gmail token for user_id=%s. Error: %s", user_id, token_result.error)
                return {"success": False, "error": f"Failed to store Gmail token: {token_result.error}"}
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
            
            # 🔍 ADD DETAILED LOGGING TO SEE WHAT THE API RETURNS
            logger.info(f"🔍 GMAIL API RESPONSE for user_id={user_id}:")
            logger.info(f"🔍 Full profile keys: {list(profile.keys()) if isinstance(profile, dict) else 'Not a dict'}")
            logger.info(f"🔍 Profile emailAddress: {profile.get('emailAddress', 'MISSING')}")
            logger.info(f"🔍 Profile messagesTotal: {profile.get('messagesTotal', 'MISSING')} (type: {type(profile.get('messagesTotal'))})")
            logger.info(f"🔍 Profile threadsTotal: {profile.get('threadsTotal', 'MISSING')} (type: {type(profile.get('threadsTotal'))})")
            logger.info(f"🔍 Profile historyId: {profile.get('historyId', 'MISSING')} (type: {type(profile.get('historyId'))})")
            logger.info(f"🔍 Full profile data: {json.dumps(profile, default=str, indent=2)}")
            
            # Extract email address for profile storage
            profile_email = profile.get('emailAddress')
            if not profile_email:
                logger.error("No email address found in Gmail profile for user_id=%s", user_id)
                return {"success": False, "error": "Could not retrieve email address from Gmail profile"}
            
            # 5. Store profile data in Convex
            try:
                # 🔍 LOG WHAT WE'RE PASSING TO store_gmail_profile
                messages_total_param = profile.get('messagesTotal')
                threads_total_param = profile.get('threadsTotal')
                history_id_param = profile.get('historyId')
                
                logger.info(f"🔍 CALLING store_gmail_profile with:")
                logger.info(f"🔍   user_id: {user_id}")
                logger.info(f"🔍   email: {profile_email}")
                logger.info(f"🔍   messages_total: {messages_total_param} (type: {type(messages_total_param)})")
                logger.info(f"🔍   threads_total: {threads_total_param} (type: {type(threads_total_param)})")
                logger.info(f"🔍   history_id: {history_id_param} (type: {type(history_id_param)})")
                
                profile_result = await store_gmail_profile(
                    user_id=user_id,
                    email=profile_email,  # Use profile_email instead of email from JWT
                    messages_total=messages_total_param,
                    threads_total=threads_total_param,
                    history_id=history_id_param
                )
                
                # 🔍 LOG THE RESPONSE FROM store_gmail_profile
                logger.info(f"🔍 store_gmail_profile RESPONSE: {json.dumps(profile_result, default=str, indent=2)}")
                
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
        # 8. OAuth completed successfully - user can now manually refresh
        logger.info(f"Gmail OAuth completed successfully for user_id={user_id} - refresh will be triggered manually")
        # 9. Return success redirect
        logger.info("Gmail OAuth flow and enqueue completed successfully for user_id=%s", user_id)
        
        # Redirect to return_url if provided, otherwise default to settings
        if return_url:
            # Validate return_url is from our frontend domain for security
            try:
                parsed_return = urlparse(return_url)
                parsed_frontend = urlparse(FRONTEND_URL)
                
                # Only allow redirects to our frontend domain
                if parsed_return.netloc == parsed_frontend.netloc or parsed_return.netloc == "":
                    # Add success query param to return URL
                    separator = "&" if "?" in return_url else "?"
                    redirect_url = f"{return_url}{separator}success=gmail_connected"
                    logger.info(f"Redirecting to return_url: {redirect_url}")
                    return RedirectResponse(url=redirect_url, status_code=302)
                else:
                    logger.warning(f"Invalid return_url domain: {parsed_return.netloc}, redirecting to settings")
            except Exception as e:
                logger.warning(f"Error parsing return_url: {e}, redirecting to settings")
        
        # Default redirect to settings integrations tab
        redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings?success=gmail_connected&tab=integrations"
        return RedirectResponse(url=redirect_url, status_code=302)
    except Exception as e:
        logger.exception("Exception in /auth/gmail/callback for user_id=%s: %s", user_id, str(e))
        return {"success": False, "error": str(e)}
