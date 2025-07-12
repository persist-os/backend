from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import logging
from app.convex_toolkit.api.youtube_convex import get_youtube_token, store_youtube_all_data, store_youtube_video_data, get_youtube_video_details
from app.youtube_toolkit.credentials import rebuild_google_credentials, get_youtube_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile, fetch_all_channel_videos
from app.utility.task_enqueue import enqueue_task
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from typing import Dict, Any, Optional
from app.youtube_toolkit.core import YoutubeToolkit
from app.convex_toolkit.core import ConvexToolkit
from app.utility.gmail_auth import get_credentials_from_tokens

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class RefreshPayload(BaseModel):
    user_id: str = Field(..., description="User ID must be a valid identifier, not 'string'")

class YouTubeRefreshRequest(BaseModel):
    video_id: str = Field(..., description="The YouTube video ID to refresh.")
    video_url: str = Field(..., description="The YouTube video URL to refresh.")

@router.post("/refresh-all")
async def refresh_all_youtube(payload: RefreshPayload, request: Request):
    """
    Enqueues a background task to refresh the YouTube channel profile and ALL channel videos for the user.
    Sets refresh=True in the enqueued payload so captions are not fetched.
    """
    try:
        enqueue_result = enqueue_task(
            user_id=payload.user_id,
            platform="youtube",
            token_data={"refresh": True}
        )
        task_name = getattr(enqueue_result, 'name', None)
        if task_name:
            logger.info(f"Cloud Task successfully enqueued with name: {task_name}")
        else:
            logger.warning("Cloud Task enqueued, but no task name found in response.")
        return {"success": True, "enqueued": True, "task_name": task_name}
    except Exception as e:
        logger.exception("Exception in /refresh-all for user_id=%s: %s", payload.user_id, str(e))
        return {"success": False, "error": str(e)}

@router.post("/refresh", response_model=Dict[str, Any])
async def refresh_youtube_video(
    refresh_request: YouTubeRefreshRequest,
    request: Request
):
    """
    Refreshes (fetches and stores) the latest YouTube video data for a given user and video.
    This is a metered endpoint and is rate-limited per user.
    Fetches captions only if the video doesn't already have them.
    """
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            from app.auth.auth_service import AuthService
            user_id = await AuthService.authenticate_request(request)
            request.state.user_id = user_id
        
        # Get YouTube credentials
        toolkit = ConvexToolkit()
        tokens_result = await toolkit.get_youtube_token(user_id)
        import json
        if isinstance(tokens_result, str):
            try:
                tokens_result = json.loads(tokens_result)
            except Exception as e:
                return {"status": "error", "error": f"Invalid token response: {tokens_result}"}
        if not tokens_result.get('success', True):
            return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
        tokens = tokens_result.get('tokens')
        if not tokens:
            return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
        if isinstance(tokens, list):
            if not tokens:
                return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
            tokens = tokens[0]
        if 'token' in tokens:
            tokens = tokens['token']
        
        try:
            from app.youtube_toolkit.credentials import get_youtube_credentials
            creds = await get_youtube_credentials(user_id)
        except Exception as creds_error:
            import traceback
            logger.error(f"Failed to create credentials: {creds_error}")
            return JSONResponse(
                status_code=400,
                content={
                    "status": "error",
                    "error": f"Failed to create credentials: {str(creds_error)}",
                    "traceback": traceback.format_exc()
                }
            )
        
        # Check if video already has captions
        video_has_captions = False
        try:
            logger.info(f"Checking if video {refresh_request.video_id} already has captions")
            existing_video_response = await get_youtube_video_details(user_id, refresh_request.video_id)
            if existing_video_response and existing_video_response.get('success') and existing_video_response.get('data'):
                video_data = existing_video_response['data'].get('video', {})
                captions = video_data.get('captions', {})
                video_has_captions = captions.get('status') == 'success'
                logger.info(f"Video {refresh_request.video_id} captions check: {video_has_captions}")
        except Exception as check_error:
            logger.warning(f"Error checking existing captions: {str(check_error)}")
        
        # Fetch video data with conditional caption fetching
        try:
            toolkit = YoutubeToolkit()
            toolkit._credentials_cache[user_id] = creds
            video_data = toolkit.get_video_metadata_and_comments(
                refresh_request.video_id, 
                user_id, 
                creds,
                include_captions=not video_has_captions
            )
            
            if "error" in video_data:
                logger.error(f"Video metadata not found: {video_data['error']}")
                return JSONResponse(
                    status_code=404,
                    content={
                        "status": "error", 
                        "error": f"Video metadata not found: {video_data['error']}"
                    }
                )
        except Exception as fetch_error:
            import traceback
            logger.error(f"YouTube API fetch error: {fetch_error}")
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "error": f"Failed to fetch YouTube data: {str(fetch_error)}",
                    "traceback": traceback.format_exc()
                }
            )
        
        # Store the updated video data
        try:
            store_result = await store_youtube_video_data(user_id, refresh_request.video_id, video_data)
        except Exception as store_error:
            import traceback
            logger.error(f"Failed to store video data: {store_error}")
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "error": f"Failed to store video data: {str(store_error)}",
                    "traceback": traceback.format_exc()
                }
            )
        return {"status": "success", "data": store_result}
    except Exception as e:
        import traceback
        error_traceback = traceback.format_exc()
        return JSONResponse(
            status_code=500, 
            content={
                "status": "error", 
                "error": f"Internal server error: {str(e)}",
                "traceback": error_traceback
            }
        ) 