from fastapi import APIRouter, HTTPException, status, Request, Form
import logging
import base64
import hmac
import hashlib
import json
from fastapi.responses import JSONResponse
from starlette.status import HTTP_400_BAD_REQUEST, HTTP_500_INTERNAL_SERVER_ERROR
import os
from app.convex_toolkit.api.insta_convex import delete_instagram_data

router = APIRouter(tags=["Instagram"])
logger = logging.getLogger(__name__)

INSTAGRAM_APP_SECRET = os.getenv("INSTAGRAM_APP_SECRET")

def parse_signed_request(signed_request: str, app_secret: str):
    try:
        encoded_sig, payload = signed_request.split('.', 1)
        sig = base64.urlsafe_b64decode(encoded_sig + '=' * (-len(encoded_sig) % 4))
        data = base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4))
        data_json = json.loads(data)
        expected_sig = hmac.new(
            app_secret.encode(),
            msg=payload.encode(),
            digestmod=hashlib.sha256
        ).digest()
        if not hmac.compare_digest(sig, expected_sig):
            logger.error("Invalid signature in signed_request")
            return None
        return data_json
    except Exception as e:
        logger.exception(f"Failed to parse signed_request: {str(e)}")
        return None

@router.post("/instagram/delete")
async def instagram_delete_callback(request: Request, signed_request: str = Form(...)):
    """
    Instagram Data Deletion Callback
    """
    if not INSTAGRAM_APP_SECRET:
        logger.error("INSTAGRAM_APP_SECRET is not set in environment.")
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="Server misconfiguration.")
    data = parse_signed_request(signed_request, INSTAGRAM_APP_SECRET)
    if not data or 'user_id' not in data:
        logger.error(f"Invalid or missing user_id in signed_request payload: {data}")
        return JSONResponse(status_code=HTTP_400_BAD_REQUEST, content={"error": "Invalid signed_request"})
    user_id = data['user_id']
    try:
        await delete_instagram_data(user_id)
        logger.info(f"Instagram data deleted for user_id={user_id}")
        return {"status": "success", "user_id": user_id}
    except Exception as e:
        logger.exception(f"Error deleting Instagram data for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.post("/instagram/deauthorize")
async def instagram_deauthorize_callback(request: Request, signed_request: str = Form(...)):
    """
    Instagram Deauthorization Callback
    """
    if not INSTAGRAM_APP_SECRET:
        logger.error("INSTAGRAM_APP_SECRET is not set in environment.")
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail="Server misconfiguration.")
    data = parse_signed_request(signed_request, INSTAGRAM_APP_SECRET)
    if not data or 'user_id' not in data:
        logger.error(f"Invalid or missing user_id in signed_request payload: {data}")
        return JSONResponse(status_code=HTTP_400_BAD_REQUEST, content={"error": "Invalid signed_request"})
    user_id = data['user_id']
    try:
        await delete_instagram_data(user_id)
        logger.info(f"Instagram deauthorized for user_id={user_id}")
        return {"status": "success", "user_id": user_id}
    except Exception as e:
        logger.exception(f"Error deauthorizing Instagram for user_id={user_id}: {str(e)}")
        raise HTTPException(status_code=HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
