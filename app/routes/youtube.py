from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
from pydantic import BaseModel
from app.convex_toolkit import ConvexToolkit
from app.youtube_toolkit.channel import fetch_youtube_profile
from app.utility.task_enqueue import enqueue_task
from agno.utils.log import logger
import json

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

class TaskPayload(BaseModel):
    user_id: str
    refresh: Optional[bool] = False

@router.post("/collect-data")
async def collect_youtube_data(payload: TaskPayload, request: Request):
    """
    Enqueues a background task to collect YouTube data for the user.
    If payload.refresh is True, this is a refresh and captions will NOT be fetched.
    If payload.refresh is False or not provided, this is a first pull and captions will be fetched.
    """
    try:
        enqueue_result = enqueue_task(
            user_id=payload.user_id,
            platform="youtube",
            token_data={"refresh": payload.refresh}
        )
        
        task_name = getattr(enqueue_result, 'name', None)
        if task_name:
            logger.info(f"Cloud Task successfully enqueued with name: {task_name}")
        else:
            logger.warning("Cloud Task enqueued, but no task name found in response.")
        
        return {"success": True, "enqueued": True, "task_name": task_name}
    except Exception as e:
        logger.exception("Exception in /collect-data for user_id=%s: %s", payload.user_id, str(e))
        return {"success": False, "error": str(e)}

from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.convex_toolkit.api.youtube_convex import store_youtube_all_data, get_all_youtube_videos

@router.post("/full-profile-collect")
async def collect_youtube_data(payload: TaskPayload, request: Request):
    """
    Fetches the YouTube channel profile and ALL channel videos for the user, and stores all data in Convex.
    If payload.refresh is True, this is a refresh and captions will NOT be fetched.
    If payload.refresh is False or not provided, this is a first pull and captions will be fetched.
    """
    toolkit = ConvexToolkit()
    try:
        # Get credentials from Convex via toolkit
        tokens_result = await toolkit.get_youtube_token(payload.user_id)
        import json
        if isinstance(tokens_result, str):
            try:
                tokens_result = json.loads(tokens_result)
            except Exception as e:
                logger.error(f"Failed to parse token response as JSON: {tokens_result}")
                return {"status": "error", "error": f"Invalid token response: {tokens_result}"}
        if not tokens_result.get('success', True):
            logger.error(f"No Youtube credentials found in Convex for user_id={payload.user_id}")
            logger.error(f"Full token response: {tokens_result}")
            return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
        tokens = tokens_result.get('tokens')
        if not tokens:
            logger.error(f"No tokens found in Convex response for user_id={payload.user_id}")
            logger.error(f"Full token response: {tokens_result}")
            return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
        if isinstance(tokens, list):
            if not tokens:
                logger.error(f"Token list is empty for user_id={payload.user_id}")
                return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
            tokens = tokens[0]
        logger.info(f"Raw tokens fetched from Convex: {tokens}")
        # Convex may return tokens as 'token' inside the dict, so extract if present
        if 'token' in tokens:
            tokens = tokens['token']
            logger.info(f"Extracted 'token' subfield from Convex response: {tokens}")
        # Use the same credential logic as youtube_refresh.py
        from app.youtube_toolkit.credentials import get_youtube_credentials
        creds = await get_youtube_credentials(payload.user_id)
        logger.info(f"Fetching YouTube data for user_id: {payload.user_id}")
        youtube_channel = fetch_youtube_profile(creds)
        if not youtube_channel or not isinstance(youtube_channel, dict):
            logger.error(f"No channel data found or channel data is not a dict for user_id={payload.user_id}: {youtube_channel}")
            return {"status": "error", "error": "No channel data found"}
        
        # Fetch existing videos from Convex to avoid refetching captions
        existing_videos = {}
        try:
            logger.info(f"Fetching existing videos from Convex for user_id: {payload.user_id}")
            existing_videos_response = await get_all_youtube_videos(payload.user_id)
            if existing_videos_response and existing_videos_response.get('success') and existing_videos_response.get('data'):
                # Convert list of videos to a dict keyed by video_id
                videos_list = existing_videos_response.get('data', {}).get('videos', [])
                for video in videos_list:
                    video_id = video.get('id')
                    if video_id:
                        existing_videos[video_id] = video
                logger.info(f"Found {len(existing_videos)} existing videos for user_id: {payload.user_id}")
            else:
                logger.info(f"No existing videos found in Convex for user_id: {payload.user_id}")
        except Exception as e:
            logger.warning(f"Error fetching existing videos from Convex for user_id {payload.user_id}: {str(e)}")
            existing_videos = {}
        
        # Only fetch captions on first pull, not on refresh
        is_refresh = bool(payload.refresh)
        include_captions = not is_refresh
        logger.info(f"Fetching videos with is_refresh={is_refresh}, include_captions={include_captions}, existing_videos_count={len(existing_videos)}")
        
        youtube_videos = fetch_all_channel_videos(
            creds,
            payload.user_id,
            max_results=10,
            include_captions=include_captions,
            include_comments=True,
            is_refresh=is_refresh,
            existing_videos=existing_videos
        )
        if isinstance(youtube_videos, str) and youtube_videos.startswith("Error"):
            logger.error(f"Error fetching YouTube videos for user_id={payload.user_id}: {youtube_videos}")
            return {"status": "error", "error": youtube_videos}
        # Unwrap if fetch_all_channel_videos returns a dict with 'videos' key
        if isinstance(youtube_videos, dict) and 'videos' in youtube_videos:
            logger.info(f"Unwrapping 'videos' key from fetch_all_channel_videos result for user_id={payload.user_id}")
            youtube_videos = youtube_videos['videos']
        if not youtube_videos or not isinstance(youtube_videos, list):
            logger.error(f"No videos data found or videos data is not a list for user_id={payload.user_id}: {youtube_videos}")
            return {"status": "error", "error": "No videos data found"}
        logger.info(f"Storing YouTube data for user_id: {payload.user_id}")
        logger.info(f"[collect_youtube_data] Payload to Convex: user_id={payload.user_id}, channel_data keys={list(youtube_channel.keys()) if isinstance(youtube_channel, dict) else 'N/A'}, videos_data count={len(youtube_videos) if isinstance(youtube_videos, list) else 'N/A'}")
        # Store all data in Convex via toolkit
        store_result_str = await store_youtube_all_data(payload.user_id, youtube_channel, youtube_videos)
        logger.info(f"[collect_youtube_data] Convex response: {store_result_str}")
        store_result = json.loads(store_result_str) if isinstance(store_result_str, str) else store_result_str
        if not store_result.get('success', True):
            error_msg = store_result.get('error') or "Unknown error from Convex"
            logger.error(f"Failed to store YouTube data for user_id={payload.user_id}: {error_msg}")
            return {"status": "error", "error": f"Failed to store YouTube data: {error_msg}"}
        logger.info(f"Successfully stored YouTube data for user_id: {payload.user_id}")
        return {"status": "complete"}
    except Exception as e:
        logger.error(f"Error in collect_youtube_data for user_id {payload.user_id}: {str(e)}", exc_info=True)
        return {"status": "error", "error": str(e)}

