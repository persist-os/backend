"""
YouTube Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, and result storage for YouTube video analysis.
"""
import time
import json
from typing import Dict, Any
from app.agents.youtube.agent import youtube_agent
from app.agents.youtube.fetch import fetch_youtube_data
from app.agents.youtube.utils import get_video_id_from_url
from app.convex_toolkit.api.youtube_convex import store_video_analysis
from app.models.youtube_models import YouTubeAnalysisResponse
from app.convex_toolkit.api.youtube_convex import get_youtube_token
from app.youtube_toolkit.credentials import rebuild_google_credentials

def run_youtube_agent(video_url: str, user_id: str) -> Dict[str, Any]:
    """
    Runs the complete YouTube agent analysis pipeline for a given video and user.

    Steps:
        1. Extracts the video ID from the URL.
        2. Fetches all relevant YouTube data (comments, captions, stats, analytics).
        3. Prepares the prompt and invokes the agent for analysis.
        4. Parses the agent's response into a structured format.
        5. Attempts to store the analysis result.
        6. Handles and reports errors robustly at each step.

    Args:
        video_url (str): The YouTube video URL to analyze.
        user_id (str): The user requesting the analysis.

    Returns:
        Dict[str, Any]:
            - On success: The structured analysis result as a dictionary.
            - On failure: A dictionary with error details and context.

    All errors are caught and reported in the returned dictionary. No exceptions are propagated.
    """
    start_time = time.time()
    video_id = get_video_id_from_url(video_url)
    if not video_id:
        return {"error": f"Could not extract video ID from URL: {video_url}", "video_url": video_url, "user_id": user_id}

    # --- Build Google credentials from Convex token ---
    token_response = get_youtube_token(user_id)
    if not token_response or not token_response.get('success') or not token_response['data'].get('tokens'):
        return {"error": "Could not fetch Google credentials from Convex.", "video_url": video_url, "user_id": user_id}
    token = token_response['data']['tokens'][0]
    creds = rebuild_google_credentials({
        'access_token': token['accessToken'],
        'refresh_token': token.get('refreshToken'),
        'token_expiry': token.get('expiryDate'),
        'token_type': token.get('tokenType', 'Bearer'),
        'scope': token.get('scope')
    })

    data, fetch_errors = fetch_youtube_data(video_url, creds, user_id=user_id)

    agent_input = f"""Analyze the YouTube video based on the provided data.\nVideo URL: {video_url}\nVideo ID: {video_id}\n\nPublic Video Statistics (Data API):\n{data['public_stats']}\n\nDetailed Private Analytics (Analytics API - requires owner permission):\n{data['analytics']}\n\nVideo Captions/Transcript:\n{data['captions']}\n\nVideo Comments:\n{data['comments']}\n\nPlease perform a comprehensive analysis following the JSON format specified in your instructions. Focus on extracting insights even if some data points contain errors (e.g., analyze captions and comments even if analytics failed)."""

    ai_analysis_dict = None
    raw_agent_response = None
    try:
        analysis_result = youtube_agent.run(agent_input, stream=False)
        raw_agent_response = analysis_result
        # Parse agent response
        if isinstance(analysis_result, YouTubeAnalysisResponse):
            ai_analysis_dict = analysis_result.model_dump()
        elif hasattr(analysis_result, 'content'):
            content = analysis_result.content
            if isinstance(content, YouTubeAnalysisResponse):
                ai_analysis_dict = content.model_dump()
            elif isinstance(content, dict):
                ai_analysis_dict = YouTubeAnalysisResponse(**content).model_dump()
            elif isinstance(content, str):
                try:
                    parsed_json = json.loads(content)
                    ai_analysis_dict = YouTubeAnalysisResponse(**parsed_json).model_dump()
                except Exception:
                    ai_analysis_dict = {"error": "Agent returned non-JSON string", "raw_response": content}
            else:
                ai_analysis_dict = {"error": "Unexpected agent response content type", "raw_response": str(content)}
        elif isinstance(analysis_result, dict):
            ai_analysis_dict = YouTubeAnalysisResponse(**analysis_result).model_dump()
        elif isinstance(analysis_result, str):
            try:
                parsed_json = json.loads(analysis_result)
                ai_analysis_dict = YouTubeAnalysisResponse(**parsed_json).model_dump()
            except Exception:
                ai_analysis_dict = {"error": "Failed to parse agent response string", "raw_response": analysis_result}
        else:
            ai_analysis_dict = {"error": "Unexpected agent response type", "raw_response": str(analysis_result)}
    except Exception as agent_error:
        ai_analysis_dict = {"error": f"Agent execution/parsing failed: {str(agent_error)}", "raw_response": str(raw_agent_response)}

    storage_error = None
    if ai_analysis_dict and "error" not in ai_analysis_dict:
        analysis_data_payload = {
            "aiAnalysis": ai_analysis_dict,
            "metadata": {
                "videoId": video_id,
                "userId": user_id,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "videoUrl": video_url,
                "agentModel": youtube_agent.model.id,
                "analysisDurationSeconds": round(time.time() - start_time, 2)
            },
            "rawData": {
                "publicStats": data['public_stats'],
                "analytics": data['analytics'],
                "captions": data['captions'],
                "comments": data['comments']
            }
        }
        try:
            response = store_video_analysis(
                user_id=user_id,
                video_id=video_id,
                analysis_data=analysis_data_payload
            )
            if not (response and response.get("success")):
                storage_error = response.get("message", "Unknown Convex error during storage")
        except Exception as store_exception:
            storage_error = f"Exception storing to Convex: {str(store_exception)}"

    final_result = ai_analysis_dict if ai_analysis_dict else {}
    final_result["video_url"] = video_url
    final_result["video_id"] = video_id
    final_result["user_id"] = user_id
    if storage_error:
        final_result["storage_error"] = storage_error
    if "error" not in final_result and (fetch_errors or not ai_analysis_dict):
        final_result["error"] = final_result.get("error", "Analysis failed or produced no result.")
    return final_result
