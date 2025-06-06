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
from app.convex_toolkit.api.youtube_analysis import store_video_analysis
from app.convex_toolkit.api.youtube_analysis import get_video_analysis, get_all_video_analyses
from app.convex_toolkit.api.youtube_convex import get_youtube_token, get_youtube_video_details
from app.models.youtube_models import YouTubeAnalysisResponse
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.utility.json_to_markdown import json_to_markdown

async def run_youtube_agent(video_url: str, user_id: str) -> Dict[str, Any]:
    """
    Runs the complete YouTube agent analysis pipeline for a given video and user.

    Steps:
        1. Extracts the video ID from the URL.
        2. Fetches all relevant YouTube data (comments, captions, stats, analytics) from Convex (not YouTube API).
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

    # --- Fetch video data from Convex (not YouTube API) ---
    try:
        convex_response = await get_youtube_video_details(user_id, video_id)
        if not convex_response or not convex_response.get('success') or not convex_response.get('data') or not convex_response['data'].get('video'):
            return {"error": "Could not fetch stored YouTube video data from Convex.", "video_url": video_url, "user_id": user_id}
        video_data = convex_response['data']['video']
        # Expecting video_data to have the same structure as what fetch_youtube_data would return
        # If not, adapt the following lines accordingly
        data = {
            "public_stats": video_data.get("public_stats", {}),
            "analytics": video_data.get("analytics", {}),
            "captions": video_data.get("captions", {}),
            "comments": video_data.get("comments", {})
        }
        fetch_errors = []
    except Exception as e:
        return {"error": f"Error fetching video data from Convex: {str(e)}", "video_url": video_url, "user_id": user_id}

    # Prepare markdown sections using the new utility
    header_section = f"# YouTube Video Analysis\n**Video URL**: {video_url}\n**Video ID**: {video_id}\n"
    
    # Convert each data section to markdown
    stats_section = json_to_markdown(
        data['public_stats'], 
        title="📊 Public Video Statistics",
        compact_mode=False
    )
    
    analytics_section = json_to_markdown(
        data['analytics'], 
        title="📈 Detailed Analytics",
        compact_mode=False
    )
    
    # Special handling for captions to preserve text formatting
    captions_data = data['captions']
    if captions_data and isinstance(captions_data, dict) and 'text' in captions_data:
        captions_section = f"### 🎥 Video Captions/Transcript\n\n```\n{captions_data['text']}\n```"
    else:
        captions_section = json_to_markdown(
            captions_data, 
            title="🎥 Video Captions/Transcript",
            compact_mode=False
        )
    
    comments_section = json_to_markdown(
        data['comments'], 
        title="💬 Video Comments",
        compact_mode=False,
        max_list_items=20  # Show more comments for sentiment analysis
    )

    # Combine all sections
    sections = [
        header_section,
        stats_section,
        analytics_section,
        captions_section,
        comments_section
    ]

    agent_input = '\n\n'.join(sections)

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

    # Always attempt to store the result in Convex, even if agent returned an error
    analysis_data_payload = {
        "aiAnalysis": ai_analysis_dict if ai_analysis_dict else {},
        "metadata": {
            "videoId": video_id,
            "userId": user_id,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "videoUrl": video_url,
            "agentModel": getattr(youtube_agent.model, 'id', 'unknown'),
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
        print("Attempting to store analysis to Convex...")
        print(f"Payload size: {len(json.dumps(analysis_data_payload)) / 1024:.2f} KB")
        storage_response = await store_video_analysis(
            user_id=user_id,
            video_id=video_id,
            analysis_data=analysis_data_payload
        )
        print("Convex storage response:", storage_response)
    except Exception as store_exception:
        storage_response = {"error": f"Exception storing to Convex: {str(store_exception)}"}

    final_result = ai_analysis_dict if ai_analysis_dict else {}
    final_result["video_url"] = video_url
    final_result["video_id"] = video_id
    final_result["user_id"] = user_id
    final_result["storage_response"] = storage_response
    if "error" not in final_result and (fetch_errors or not ai_analysis_dict):
        final_result["error"] = final_result.get("error", "Analysis failed or produced no result.")
    return final_result