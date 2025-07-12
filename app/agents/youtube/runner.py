"""
YouTube Agent orchestration and pipeline logic.

Coordinates the full analysis workflow, including data fetching, agent execution, response parsing, and result storage for YouTube video analysis.
"""
import time
import json
import logging
from typing import Dict, Any, Optional
from app.agents.youtube.agent import youtube_agent
from app.agents.youtube.utils import get_video_id_from_url
from app.convex_toolkit.api.youtube_analysis import store_video_analysis
from app.convex_toolkit.api.youtube_analysis import get_video_analysis, get_all_video_analyses
from app.convex_toolkit.api.youtube_convex import get_youtube_token, get_youtube_video_details
from app.models.youtube_models import YouTubeAnalysisResponse
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.utility.json_to_markdown import json_to_markdown

# Set up logging for YouTube analysis
logger = logging.getLogger(__name__)

async def run_youtube_agent(video_url: str, user_id: str, agent_context: Optional[str] = None) -> Dict[str, Any]:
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
        agent_context (Optional[str]): User and persona context for personalized analysis.

    Returns:
        Dict[str, Any]:
            - On success: The structured analysis result as a dictionary.
            - On failure: A dictionary with error details and context.

    All errors are caught and reported in the returned dictionary. No exceptions are propagated.
    """
    start_time = time.time()
    logger.info(f"Starting YouTube analysis for video_url: {video_url}, user_id: {user_id}")
    
    video_id = get_video_id_from_url(video_url)
    if not video_id:
        logger.error(f"Failed to extract video ID from URL: {video_url}")
        return {"error": f"Could not extract video ID from URL: {video_url}", "video_url": video_url, "user_id": user_id}

    logger.info(f"Extracted video_id: {video_id}")

    # --- Fetch video data from Convex (not YouTube API) ---
    try:
        logger.info(f"Fetching video data from Convex for user_id: {user_id}, video_id: {video_id}")
        convex_response = await get_youtube_video_details(user_id, video_id)
        
        logger.info(f"Convex response received: {type(convex_response)}")
        logger.debug(f"Full Convex response: {json.dumps(convex_response, indent=2) if convex_response else 'None'}")
        
        if not convex_response or not convex_response.get('success') or not convex_response.get('data') or not convex_response['data'].get('video'):
            logger.error(f"Invalid or empty Convex response structure: {convex_response}")
            return {"error": "Could not fetch stored YouTube video data from Convex.", "video_url": video_url, "user_id": user_id}
        
        video_data = convex_response['data']['video']
        logger.info(f"Video data structure keys: {list(video_data.keys()) if isinstance(video_data, dict) else 'Not a dict'}")
        
        # video_data is expected to match the structure required by the agent and downstream consumers
        data = {
            "public_stats": video_data.get("public_stats", {}),
            "analytics": video_data.get("analytics", {}),
            "captions": video_data.get("captions", {}),
            "comments": video_data.get("comments", {})
        }
        
        # Log data structure and content
        logger.info(f"Extracted data structure:")
        logger.info(f"  - public_stats: {type(data['public_stats'])}, keys: {list(data['public_stats'].keys()) if isinstance(data['public_stats'], dict) else 'Not a dict'}")
        logger.info(f"  - analytics: {type(data['analytics'])}, keys: {list(data['analytics'].keys()) if isinstance(data['analytics'], dict) else 'Not a dict'}")
        logger.info(f"  - captions: {type(data['captions'])}, keys: {list(data['captions'].keys()) if isinstance(data['captions'], dict) else 'Not a dict'}")
        logger.info(f"  - comments: {type(data['comments'])}, keys: {list(data['comments'].keys()) if isinstance(data['comments'], dict) else 'Not a dict'}")
        
        # Log specific content details
        if data['captions'] and isinstance(data['captions'], dict):
            caption_text = data['captions'].get('text', '')
            logger.info(f"Captions text length: {len(caption_text)} characters")
            logger.debug(f"Captions preview: {caption_text[:200]}..." if len(caption_text) > 200 else f"Full captions: {caption_text}")
        
        if data['comments'] and isinstance(data['comments'], dict):
            comments_list = data['comments'].get('comments', [])
            logger.info(f"Comments count: {len(comments_list) if isinstance(comments_list, list) else 'Not a list'}")
            if isinstance(comments_list, list) and len(comments_list) > 0:
                logger.debug(f"First comment example: {comments_list[0] if comments_list else 'None'}")
        
        if data['public_stats'] and isinstance(data['public_stats'], dict):
            logger.info(f"Public stats available: {list(data['public_stats'].keys())}")
        
        fetch_errors = []
    except Exception as e:
        logger.error(f"Error fetching video data from Convex: {str(e)}", exc_info=True)
        return {"error": f"Error fetching video data from Convex: {str(e)}", "video_url": video_url, "user_id": user_id}

    # Prepare markdown sections using the new utility
    logger.info("Preparing markdown sections for agent input")
    
    header_section = f"# YouTube Video Analysis\n**Video URL**: {video_url}\n**Video ID**: {video_id}\n"
    
    # Convert each data section to markdown
    stats_section = json_to_markdown(
        data['public_stats'], 
        title="📊 Public Video Statistics",
        compact_mode=False
    )
    logger.debug(f"Stats section length: {len(stats_section)} characters")
    
    analytics_section = json_to_markdown(
        data['analytics'], 
        title="📈 Detailed Analytics",
        compact_mode=False
    )
    logger.debug(f"Analytics section length: {len(analytics_section)} characters")
    
    # Enhanced transcript/captions processing for all content types
    captions_data = data['captions']
    if captions_data and isinstance(captions_data, dict) and 'text' in captions_data:
        transcript_text = captions_data['text']
        logger.info(f"Processing transcript text: {len(transcript_text)} characters")
        
        # Universal content analysis - works for any video type
        word_count = len(transcript_text.split())
        char_count = len(transcript_text)
        
        # Extract key speaking points (non-music notation lines)
        speaking_lines = [line.strip() for line in transcript_text.split('\n') 
                         if line.strip() and not line.strip().startswith('[') and len(line.strip()) > 5]
        
        logger.info(f"Transcript analysis: {word_count} words, {char_count} characters, {len(speaking_lines)} speaking lines")
        
        # Enhanced formatting for any content type
        captions_section = f"""### 🎥 Video Transcript & Content Analysis

**Content Analysis Context**:
- Total transcript length: {char_count} characters
- Estimated word count: {word_count} words
- Speaking segments: {len(speaking_lines)} key phrases/sentences
- Content density: {'High' if word_count > 500 else 'Medium' if word_count > 150 else 'Low'}

**Full Transcript**:
```
{transcript_text}
```

**Key Speaking Points for Analysis**:
{chr(10).join([f"- {line}" for line in speaking_lines[:12]])}

**Content Pattern Recognition**:
- Transcript structure suggests: {'Structured presentation' if len(speaking_lines) > 20 else 'Conversational format' if len(speaking_lines) > 10 else 'Brief/concise delivery'}
- Communication style: {'Detailed explanation' if word_count > 800 else 'Moderate pacing' if word_count > 300 else 'Quick delivery'}
"""
    else:
        logger.warning("No captions text found in captions data")
        captions_section = json_to_markdown(
            captions_data, 
            title="🎥 Video Captions/Transcript",
            compact_mode=False
        )
    
    logger.debug(f"Captions section length: {len(captions_section)} characters")
    
    # Enhanced comments section with universal engagement analysis
    comments_data = data['comments']
    comments_section = json_to_markdown(
        comments_data, 
        title="💬 Video Comments & Engagement Patterns",
        compact_mode=False,
        max_list_items=25  # Show more comments for deeper sentiment analysis
    )
    
    # Universal engagement intelligence for all content types
    if isinstance(comments_data, dict) and 'comments' in comments_data:
        comments_list = comments_data.get('comments', [])
        if comments_list:
            logger.info(f"Processing {len(comments_list)} comments for engagement analysis")
            # Analyze comment characteristics
            total_comments = len(comments_list)
            avg_comment_length = sum(len(str(comment.get('text', ''))) for comment in comments_list if isinstance(comment, dict)) / max(total_comments, 1)
            
            logger.info(f"Comment analysis: {total_comments} comments, avg length: {avg_comment_length:.1f} characters")
            
            comments_section += f"""

**Universal Engagement Intelligence**:
- Total comments analyzed: {total_comments}
- Average comment length: {avg_comment_length:.0f} characters
- Engagement depth: {'High' if total_comments > 15 else 'Medium' if total_comments > 8 else 'Low'}
- Audience interaction style: {'Detailed discussions' if avg_comment_length > 50 else 'Quick reactions' if avg_comment_length > 20 else 'Brief responses'}
- Community activity: {'Very active' if total_comments > 20 else 'Moderately active' if total_comments > 10 else 'Limited activity'}
"""
    else:
        logger.warning("No comments found in comments data")
    
    logger.debug(f"Comments section length: {len(comments_section)} characters")

    # Combine all sections
    sections = [
        header_section,
        stats_section,
        analytics_section,
        captions_section,
        comments_section
    ]

    agent_input = '\n\n'.join(sections)
    
    # Add user/persona context if provided
    if agent_context:
        logger.info(f"Adding user/persona context: {len(agent_context)} characters")
        agent_input = f"{agent_context}\n\n" + agent_input
    else:
        logger.warning("No user/persona context provided")
    
    logger.info(f"Final agent input length: {len(agent_input)} characters")
    logger.debug(f"Agent input preview (first 500 chars): {agent_input[:500]}...")

    # Run the agent
    ai_analysis_dict = None
    raw_agent_response = None
    try:
        logger.info("Running YouTube analysis agent...")
        analysis_result = youtube_agent.run(agent_input, stream=False)
        raw_agent_response = analysis_result
        logger.info(f"Agent completed. Response type: {type(analysis_result)}")
        
        # Parse agent response
        if isinstance(analysis_result, YouTubeAnalysisResponse):
            logger.info("Agent returned YouTubeAnalysisResponse object directly")
            ai_analysis_dict = analysis_result.model_dump()
        elif hasattr(analysis_result, 'content'):
            logger.info("Agent returned object with content attribute")
            content = analysis_result.content
            if isinstance(content, YouTubeAnalysisResponse):
                ai_analysis_dict = content.model_dump()
            elif isinstance(content, dict):
                logger.info("Converting dict content to YouTubeAnalysisResponse")
                ai_analysis_dict = YouTubeAnalysisResponse(**content).model_dump()
            elif isinstance(content, str):
                logger.info("Parsing string content as JSON")
                try:
                    parsed_json = json.loads(content)
                    ai_analysis_dict = YouTubeAnalysisResponse(**parsed_json).model_dump()
                except Exception as parse_error:
                    logger.error(f"Failed to parse string content as JSON: {parse_error}")
                    ai_analysis_dict = {"error": "Agent returned non-JSON string", "raw_response": content}
            else:
                logger.error(f"Unexpected content type: {type(content)}")
                ai_analysis_dict = {"error": "Unexpected agent response content type", "raw_response": str(content)}
        elif isinstance(analysis_result, dict):
            logger.info("Agent returned dict, converting to YouTubeAnalysisResponse")
            ai_analysis_dict = YouTubeAnalysisResponse(**analysis_result).model_dump()
        elif isinstance(analysis_result, str):
            logger.info("Agent returned string, parsing as JSON")
            try:
                parsed_json = json.loads(analysis_result)
                ai_analysis_dict = YouTubeAnalysisResponse(**parsed_json).model_dump()
            except Exception as parse_error:
                logger.error(f"Failed to parse string response as JSON: {parse_error}")
                ai_analysis_dict = {"error": "Failed to parse agent response string", "raw_response": analysis_result}
        else:
            logger.error(f"Unexpected agent response type: {type(analysis_result)}")
            ai_analysis_dict = {"error": "Unexpected agent response type", "raw_response": str(analysis_result)}
            
        logger.info(f"Final analysis result keys: {list(ai_analysis_dict.keys()) if isinstance(ai_analysis_dict, dict) else 'Not a dict'}")
        
    except Exception as agent_error:
        logger.error(f"Agent execution/parsing failed: {str(agent_error)}", exc_info=True)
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
        logger.info("Attempting to store analysis to Convex...")
        payload_size = len(json.dumps(analysis_data_payload)) / 1024
        logger.info(f"Payload size: {payload_size:.2f} KB")
        
        storage_response = await store_video_analysis(
            user_id=user_id,
            video_id=video_id,
            analysis_data=analysis_data_payload
        )
        logger.info(f"Convex storage response: {storage_response}")
    except Exception as store_exception:
        logger.error(f"Exception storing to Convex: {str(store_exception)}", exc_info=True)
        storage_response = {"error": f"Exception storing to Convex: {str(store_exception)}"}

    final_result = ai_analysis_dict if ai_analysis_dict else {}
    final_result["video_url"] = video_url
    final_result["video_id"] = video_id
    final_result["user_id"] = user_id
    final_result["storage_response"] = storage_response
    
    if "error" not in final_result and (fetch_errors or not ai_analysis_dict):
        final_result["error"] = final_result.get("error", "Analysis failed or produced no result.")
    
    logger.info(f"YouTube analysis completed in {time.time() - start_time:.2f} seconds")
    return final_result