from fastapi import APIRouter, HTTPException, status, Request, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.youtube.runner import run_youtube_agent
from app.convex_toolkit.api.youtube_convex import store_youtube_channel_data, store_youtube_video_data, get_youtube_token
from app.convex_toolkit.api.youtube_analysis import store_video_analysis, get_video_analysis, get_all_video_analyses
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile
from app.utility.json_to_markdown import clean_analysis_insights
from app.agents.youtube.fetch import fetch_youtube_data
from app.auth.auth_service import AuthService
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)


class YouTubeAnalysisRequest(BaseModel):
    """Request model for YouTube analysis."""
    video_url: str = Field(..., description="The URL of the YouTube video to analyze.")
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    format: Optional[str] = Field(default="markdown", description="Response format: 'json', 'markdown', or 'both'")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "video_url": "https://www.youtube.com/watch",
                    "user_id": "user123",
                    "format": "markdown"
                }
            ]
        }
    }

class YouTubeRefreshRequest(BaseModel):
    video_id: str = Field(..., description="The YouTube video ID to refresh.")
    video_url: str = Field(..., description="The YouTube video URL to refresh.")

@router.post("/analyze", response_model=Dict[str, Any])
async def analyze_youtube_video(
    video_request: YouTubeAnalysisRequest,
    background_tasks: BackgroundTasks,
    request: Request
):
    """
    Analyze a YouTube video URL using the YouTube agent.
    
    This endpoint accepts a YouTube video URL and user ID, then returns an analysis 
    of the video's content, engagement metrics, and other relevant information.
    
    Args:
        video_request: The request payload containing the YouTube video URL and user ID
        background_tasks: FastAPI background tasks for async processing
        request: The incoming request object
        
    Returns:
        Dict containing the analysis result or error details
    """
    try:
        # Run the agent asynchronously with the provided user ID
        result = await run_youtube_agent(
            video_url=video_request.video_url,
            user_id=video_request.user_id
        )
        
        if "error" in result:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"error": result["error"]}
            )
        
        # Prepare response based on requested format
        response_data = {"status": "success", "data": result}
        
        # Add markdown version if requested
        if video_request.format in ["markdown", "both"]:
            try:
                
                markdown_content = clean_analysis_insights(
                    insights_data=result
                )
                
                print(f"DEBUG: Markdown: {markdown_content}")
                
                if video_request.format == "markdown":
                    return {"status": "success", "markdown": markdown_content}
                else:  # both
                    response_data["markdown"] = markdown_content
            except Exception as e:
                # If markdown conversion fails, log detailed error
                print(f"ERROR: Markdown conversion failed: {str(e)}")
                print(f"ERROR: Exception type: {type(e)}")
                import traceback
                print(f"ERROR: Full traceback: {traceback.format_exc()}")
                
                # For markdown-only requests, return the error instead of falling back to JSON
                if video_request.format == "markdown":
                    return {
                        "status": "error", 
                        "error": f"Markdown conversion failed: {str(e)}",
                        "fallback_data": result
                    }
                # For "both" requests, continue with just JSON
        
        return response_data
        
    except HTTPException as http_exc:
        # Re-raise HTTPException to ensure FastAPI handles it correctly
        raise http_exc
        
    except Exception as e:
        # Catch any other unexpected errors during the process
        error_msg = f"An unexpected error occurred during YouTube analysis: {str(e)}"
        print(error_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )

@router.post("/refresh", response_model=Dict[str, Any])
async def refresh_youtube_video(
    refresh_request: YouTubeRefreshRequest,
    request: Request
):
    """
    Refreshes (fetches and stores) the latest YouTube video data for a given user and video.
    This is a metered endpoint and is rate-limited per user.
    """
    try:
        # Step 1: Get authenticated user_id from middleware with better error handling
        user_id = getattr(request.state, "user_id", None)
        print(f"DEBUG: user_id from request.state: {user_id}")
        
        if not user_id:
            # Fallback: Try to authenticate using AuthService
            try:
                print("DEBUG: Attempting fallback authentication using AuthService")
                user_id = await AuthService.authenticate_request(request)
                print(f"DEBUG: Fallback authentication successful, user_id: {user_id}")
                # Set in request.state for future use
                request.state.user_id = user_id
            except Exception as auth_error:
                # Try to extract from Authorization header if middleware failed
                auth_header = request.headers.get("authorization", "")
                print(f"DEBUG: Authorization header present: {bool(auth_header)}")
                print(f"DEBUG: AuthService authentication failed: {str(auth_error)}")
                
                return JSONResponse(
                    status_code=401, 
                    content={
                        "status": "error", 
                        "error": "Authentication required - user_id not found in request state",
                        "debug": {
                            "has_auth_header": bool(auth_header),
                            "middleware_auth_failed": True,
                            "fallback_auth_error": str(auth_error),
                            "request_state_keys": list(vars(request.state).keys()) if hasattr(request, 'state') else []
                        }
                    }
                )
        
        print(f"DEBUG: Processing refresh for user_id: {user_id}, video_id: {refresh_request.video_id}")
        
        # Step 2: Get YouTube credentials for the user with detailed error handling
        try:
            token_response = await get_youtube_token(user_id)
            print(f"DEBUG: Token response success: {token_response.get('success') if token_response else None}")
        except Exception as token_error:
            print(f"ERROR: Failed to get YouTube token: {str(token_error)}")
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error", 
                    "error": f"Failed to retrieve YouTube credentials: {str(token_error)}"
                }
            )
        
        if not token_response or not token_response.get('success'):
            return JSONResponse(
                status_code=400,
                content={
                    "status": "error", 
                    "error": "YouTube not connected - no valid credentials found",
                    "debug": {
                        "token_response_exists": bool(token_response),
                        "token_response_success": token_response.get('success') if token_response else None
                    }
                }
            )
            
        tokens_data = token_response.get('data', {}).get('tokens')
        if not tokens_data or len(tokens_data) == 0:
            return JSONResponse(
                status_code=400,
                content={
                    "status": "error", 
                    "error": "No YouTube tokens found for user",
                    "debug": {
                        "tokens_data_exists": bool(tokens_data),
                        "tokens_count": len(tokens_data) if tokens_data else 0
                    }
                }
            )
        
        token = tokens_data[0]
        print(f"DEBUG: Using token with access_token length: {len(token.get('accessToken', ''))}")
        
        # Step 3: Rebuild Google credentials with error handling
        try:
            creds = rebuild_google_credentials({
                'access_token': token['accessToken'],
                'refresh_token': token.get('refreshToken'),
                'token_expiry': token.get('expiryDate'),
                'token_type': token.get('tokenType', 'Bearer'),
                'scope': token.get('scope')
            })
            print("DEBUG: Successfully rebuilt Google credentials")
        except Exception as creds_error:
            print(f"ERROR: Failed to rebuild Google credentials: {str(creds_error)}")
            return JSONResponse(
                status_code=400,
                content={
                    "status": "error", 
                    "error": f"Invalid YouTube credentials: {str(creds_error)}"
                }
            )
        
        # Step 4: Fetch latest data from YouTube with error handling
        try:
            print(f"DEBUG: Fetching YouTube data for URL: {refresh_request.video_url}")
            
            # First, get the complete video metadata
            print(f"DEBUG: Fetching complete video metadata for video_id: {refresh_request.video_id}")
            complete_metadata = await fetch_complete_video_metadata(creds, refresh_request.video_id)
            print(f"DEBUG: Complete metadata keys: {list(complete_metadata.keys()) if complete_metadata else None}")
            
            if "error" in complete_metadata:
                return JSONResponse(
                    status_code=404,
                    content={
                        "status": "error", 
                        "error": f"Video metadata not found: {complete_metadata['error']}"
                    }
                )
            
            # Then, get the supplementary data (comments, captions, analytics)
            supplementary_data, fetch_errors = await fetch_youtube_data(refresh_request.video_url, creds, user_id=user_id)
            print(f"DEBUG: Supplementary data fetch completed. Data keys: {list(supplementary_data.keys()) if supplementary_data else None}")
            print(f"DEBUG: Fetch errors: {fetch_errors}")
            
            # Combine complete metadata with supplementary data
            combined_data = {
                **complete_metadata,  # Basic video metadata (title, description, stats, etc.)
                **supplementary_data  # Supplementary data (comments, captions, analytics, public_stats)
            }
            print(f"DEBUG: Combined data keys: {list(combined_data.keys())}")
            
        except Exception as fetch_error:
            print(f"ERROR: Failed to fetch YouTube data: {str(fetch_error)}")
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error", 
                    "error": f"Failed to fetch YouTube data: {str(fetch_error)}"
                }
            )
        
        # Step 5: Store in Convex with error handling
        try:
            print(f"DEBUG: Storing combined video data for video_id: {refresh_request.video_id}")
            store_result = await store_youtube_video_data(user_id, refresh_request.video_id, combined_data)
            print(f"DEBUG: Store result: {store_result}")
        except Exception as store_error:
            print(f"ERROR: Failed to store video data: {str(store_error)}")
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error", 
                    "error": f"Failed to store video data: {str(store_error)}"
                }
            )
        
        if not store_result.get('success', True):
            return JSONResponse(
                status_code=500, 
                content={
                    "status": "error", 
                    "error": store_result.get('error', 'Failed to store video data'),
                    "debug": {"store_result": store_result}
                }
            )
        
        print(f"DEBUG: Refresh completed successfully for video_id: {refresh_request.video_id}")
        return {"status": "success", "data": store_result, "fetch_errors": fetch_errors}
        
    except Exception as e:
        # Enhanced error logging
        import traceback
        error_traceback = traceback.format_exc()
        print(f"ERROR: Unexpected error in refresh_youtube_video: {str(e)}")
        print(f"ERROR: Full traceback: {error_traceback}")
        
        return JSONResponse(
            status_code=500, 
            content={
                "status": "error", 
                "error": f"Internal server error: {str(e)}",
                "debug": {
                    "video_id": refresh_request.video_id,
                    "video_url": refresh_request.video_url,
                    "error_type": type(e).__name__
                }
            }
        )

async def fetch_complete_video_metadata(credentials, video_id: str) -> Dict[str, Any]:
    """
    Fetch complete YouTube video metadata including snippet, statistics, content details, and status.
    Returns formatted data similar to the existing video format.
    """
    try:
        youtube = build("youtube", "v3", credentials=credentials)
        request = youtube.videos().list(
            part="snippet,statistics,contentDetails,status",
            id=video_id
        )
        response = request.execute()
        
        if not response.get("items"):
            return {"error": f"Video {video_id} not found"}
        
        video = response["items"][0]
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        
        # Format the data to match existing schema structure
        formatted_data = {
            "id": video_id,
            "videoId": video_id,
            "url": video_url,
            "snippet": {
                "title": video["snippet"]["title"],
                "description": video["snippet"]["description"],
                "published_at": video["snippet"]["publishedAt"],
                "channel": {
                    "id": video["snippet"]["channelId"],
                    "title": video["snippet"]["channelTitle"]
                },
                "thumbnails": {
                    "default": video["snippet"]["thumbnails"].get("default", {}).get("url"),
                    "medium": video["snippet"]["thumbnails"].get("medium", {}).get("url"),
                    "high": video["snippet"]["thumbnails"].get("high", {}).get("url"),
                    "standard": video["snippet"]["thumbnails"].get("standard", {}).get("url"),
                    "maxres": video["snippet"]["thumbnails"].get("maxres", {}).get("url")
                },
                "tags": video["snippet"].get("tags", [])
            },
            "statistics": {
                "views": int(video["statistics"].get("viewCount", 0)),
                "likes": int(video["statistics"].get("likeCount", 0)),
                "dislikes": int(video["statistics"].get("dislikeCount", 0)),
                "comments": int(video["statistics"].get("commentCount", 0))
            },
            "content_details": {
                "duration": video["contentDetails"]["duration"],
                "definition": video["contentDetails"]["definition"],
                "dimension": video["contentDetails"]["dimension"],
                "has_captions": video["contentDetails"].get("caption") == "true",
                "is_live": video["contentDetails"].get("liveBroadcastContent") == "live"
            },
            "status": {
                "privacyStatus": video["status"]["privacyStatus"],
                "uploadStatus": video["status"]["uploadStatus"],
                "embeddable": video["status"].get("embeddable", True),
                "license": video["status"].get("license", "youtube"),
                "madeForKids": video["status"].get("madeForKids", False),
                "selfDeclaredMadeForKids": video["status"].get("selfDeclaredMadeForKids", False),
                "publicStatsViewable": video["status"].get("publicStatsViewable", True)
            }
        }
        
        return formatted_data
        
    except HttpError as e:
        return {"error": f"YouTube API error: {e.resp.status} - {e.content}"}
    except Exception as e:
        return {"error": f"Error fetching video metadata: {str(e)}"}