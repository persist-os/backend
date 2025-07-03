from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
import logging
from app.gmail_toolkit.fetch_threads import fetch_threads
from app.gmail_toolkit.credentials import get_gmail_credentials
from app.convex_toolkit.api.gmail_profile import store_all_gmail_data
from googleapiclient.discovery import build

router = APIRouter(prefix="/gmail", tags=["Gmail"])

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

@router.post("/batch-refresh")
async def refresh_gmail_batch(request: Request):
    """
    Fetches the user's Gmail profile and latest threads, then stores them in Convex.
    Returns a status dict with counts and storage result.
    """
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            raise HTTPException(status_code=401, detail="Authentication required")
        logger.info(f"Received Gmail batch refresh request for user_id={user_id}")
        # 1. Get Gmail credentials
        credentials = await get_gmail_credentials(user_id)
        # 2. Get Gmail profile (for email address)
        service = build('gmail', 'v1', credentials=credentials)
        account = service.users().getProfile(userId='me').execute()
        if 'emailAddress' in account and 'email' not in account:
            account['email'] = account['emailAddress']
        # 3. Fetch latest threads (limit to 20)
        threads = await fetch_threads(user_id, max_results=50)
        # 4. Store in Convex
        result = await store_all_gmail_data(user_id, account, [], threads)
        return {
            "status": "success",
            "threads_fetched": len(threads),
            "account_email": account.get('email'),
            "convex_result": result
        }
    except Exception as e:
        logger.exception("Error in Gmail batch refresh endpoint")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})
