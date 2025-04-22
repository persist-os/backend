""" Youtube agent for analyzing YouTube videos and providing insights.

This agent analyzes Youtube videos and provides insights.

It uses the official Youtube Data API and the official YouTube Analytics API, pulling credentials from Convex.

It now uses the Google Gemini model via Vertex AI.

"""

import os
import requests  # Added
import json      # Added
import concurrent.futures
from urllib.parse import urlparse, parse_qs # Added
from google import genai
from app.utility import (
    load_prompt
)
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.google_credentials import get_credentials
from agno.agent import Agent
from agno.models.google import Gemini
from app.convex_toolkit.api.youtube_convex import store_video_analysis

from typing import List, Optional
from app.youtube_toolkit import YoutubeToolkit
from pydantic import BaseModel
import time
from typing import List, Optional, Dict # Add Dict here

"""
YouTube Video Analysis Agent using Google Gemini and YouTube APIs.

This module defines an agent responsible for analyzing YouTube videos.
It leverages the YouTube Data API v3 and YouTube Analytics API v2 via the
`YoutubeToolkit` to fetch video details (captions, comments, public stats,
private analytics).

The fetched data is then passed to a Google Gemini model (via Vertex AI)
configured using the `agno` library. The agent uses specific prompts and a
Pydantic model (`YouTubeAnalysisResponse`) to structure the analysis request
and parse the AI's response.

Finally, the structured analysis results are stored in a Convex database using
the `store_video_analysis` function.

Required Environment Variables:
    - GOOGLE_PROJECT_ID: Google Cloud Project ID.
    - GOOGLE_LOCATION: Google Cloud Project Location (e.g., us-central1).
    - YOUTUBE_CLIENT_ID: OAuth Client ID for YouTube API access.
    - YOUTUBE_CLIENT_SECRET: OAuth Client Secret for YouTube API access.
    - CONVEX_URL: Deployment URL for the Convex backend.
    - CONVEX_API_KEY: API key for authenticating with the Convex backend API.
"""

import os
# import requests # Removed - Not directly used
import json
from urllib.parse import urlparse, parse_qs
import time
from typing import List, Optional

from google import genai
from pydantic import BaseModel

from agno.agent import Agent
from agno.models.google import Gemini

from app.utility import load_prompt
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.google_credentials import get_credentials
from app.convex_toolkit.api.youtube_convex import store_video_analysis
from app.youtube_toolkit import YoutubeToolkit


# --- Pydantic Models for Structured AI Response ---

class CommentAnalysis(BaseModel):
    """Analysis derived specifically from video comments."""
    commentSectionScore: int
    commentSectionScoreExplanation: str
    overallSentiment: int
    overallSentimentExplanation: str
    keyTakeaways: List[str]
    commonReactions: List[str]
    frequentWords: List[str]
    highPriority: List[str] # e.g., questions needing answers, urgent feedback
    questions: List[str]

class NarrativeAnalysis(BaseModel):
    """Analysis of the video's storytelling and structure."""
    narrativeScore: int
    narrativeScoreExplanation: str
    emotionalJourney: str
    storytellingTechniques: List[str]
    psychologicalHooks: List[str]
    pacingAndFlow: str

class OptimizationRecommendations(BaseModel):
    """Actionable suggestions for improving the video or future content."""
    narrativeImprovements: str
    engagementEnhancements: str
    cognitiveFlowOptimizations: str

class CompetitiveEdge(BaseModel):
    """Analysis of the video's unique positioning and potential."""
    uniqueStrengths: List[str]
    growthVectors: List[str] # Potential areas for expansion or related content
    audienceConnection: str # How well the video resonates with its target audience

class SuggestionsForNextVideos(BaseModel):
    """Ideas for subsequent video content based on the analysis."""
    recommendedTopics: List[str]
    potentialTitles: List[str]
    contentStyleEnhancements: str
    audienceTargeting: str
    innovationOpportunities: str

class YouTubeAnalysisResponse(BaseModel):
    """Defines the expected structure for the AI's analysis output."""
    mainTopics: List[str]
    contentType: str # e.g., Tutorial, Review, Vlog, Entertainment
    engagementTriggers: List[str] # Specific elements designed to engage viewers
    audienceReaction: CommentAnalysis
    narrativeAnalysis: NarrativeAnalysis
    optimizationRecommendations: OptimizationRecommendations
    competitiveEdge: CompetitiveEdge
    suggestionsForNextVideos: SuggestionsForNextVideos
    performanceScore: int # Overall score based on the analysis (e.g., 1-10)
    performanceScoreExplanation: str


# --- Prompt Loading ---

def load_youtube_prompts() -> Dict[str, str]:
    """
    Loads the description and instruction prompts for the YouTube agent.

    Looks for 'description.txt' and 'instructions.txt' within the
    '/app/prompts/youtube/' directory relative to the project root.

    Returns:
        A dictionary containing the loaded prompts keyed by name ('description', 'instructions').

    Raises:
        FileNotFoundError: If any required prompt file is not found.
    """
    required_prompts = ['description', 'instructions']
    prompts = {}
    # Assuming load_prompt handles path resolution correctly based on project structure
    prompt_dir = "youtube" # Directory within the standard prompt location
    for prompt_name in required_prompts:
        try:
            # Construct the path identifier expected by load_prompt
            prompt_path_id = f"{prompt_dir}/{prompt_name}"
            prompts[prompt_name] = load_prompt(prompt_path_id)
            print(f"Loaded prompt: {prompt_name} (from {prompt_path_id})")
        except FileNotFoundError as e:
            # Provide a more specific error message about the expected location
            print(f"Error: Required prompt file '{prompt_name}.txt' not found "
                  f"in the expected prompt directory for '{prompt_dir}'.")
            raise e # Re-raise the original exception
    return prompts


# --- Agent Initialization ---

print("Initializing YouTube Agent components...")
prompts = load_youtube_prompts()

# Initialize Gemini Client via Vertex AI
print("Initializing Google Credentials and Gemini Client...")
credentials = get_credentials()
client = genai.Client(
    vertexai=True,
    project=GOOGLE_PROJECT_ID,
    location=GOOGLE_LOCATION,
    credentials=credentials
)
print("Gemini Client initialized.")

# Configure the Agent
youtube_agent = Agent(
    name="YouTube Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp", 
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=YouTubeAnalysisResponse,
    description=prompts['description'],
    instructions=prompts['instructions'],
    add_datetime_to_instructions=True
)
print("YouTube Agent configured.")


# --- Helper Functions ---

def get_video_id_from_url(url: str) -> Optional[str]:
    """
    Extracts the YouTube video ID from various URL formats.

    Args:
        url: The YouTube video URL string.

    Returns:
        The extracted video ID string, or None if parsing fails.
    """
    try:
        parsed_url = urlparse(url)
        if parsed_url.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
            if parsed_url.path == '/watch':
                query_params = parse_qs(parsed_url.query)
                return query_params.get('v', [None])[0]
            elif parsed_url.path.startswith('/embed/'):
                return parsed_url.path.split('/embed/')[1].split('?')[0] # Handle query params
            elif parsed_url.path.startswith('/v/'):
                return parsed_url.path.split('/v/')[1].split('?')[0] # Handle query params
            elif parsed_url.path.startswith('/shorts/'):
                 return parsed_url.path.split('/shorts/')[1].split('?')[0] # Handle shorts
        elif parsed_url.hostname == 'youtu.be':
            return parsed_url.path[1:].split('?')[0] # Handle query params
    except Exception as e:
        print(f"Error parsing video ID from URL '{url}': {e}")
    return None


# --- Main Agent Execution Logic ---

def run_youtube_agent(video_url: str, user_id: str) -> Dict:
    """
    Orchestrates the analysis of a YouTube video using parallel data fetching.

    Steps:
    1. Extracts the video ID from the URL.
    2. Initializes the YoutubeToolkit.
    3. Fetches comments, captions, public stats, and private analytics *in parallel*.
    4. Constructs the input prompt for the Gemini model.
    5. Runs the analysis using the configured `youtube_agent`.
    6. Parses the structured response (or handles errors).
    7. Stores the successful analysis result in Convex.

    Args:
        video_url: The URL of the YouTube video to analyze.
        user_id: The Convex user ID associated with the request, used for
                 fetching YouTube API credentials and storing results.

    Returns:
        A dictionary containing the structured analysis (`YouTubeAnalysisResponse` as dict)
        if successful, or an error dictionary if any step fails. May include
        a 'storage_error' key if storing the result fails.
    """
    start_time = time.time()
    print(f"\n▶️ [{time.strftime('%H:%M:%S')}] Starting analysis for video: {video_url} (User: {user_id})")

    video_id = get_video_id_from_url(video_url)
    if not video_id:
        error_msg = f"❌ Error: Could not extract video ID from URL: {video_url}"
        print(error_msg)
        return {"error": error_msg, "video_url": video_url, "user_id": user_id, "video_id": None} # Add video_id=None

    # Instantiate toolkit within the run
    youtube_toolkit = YoutubeToolkit()

    # --- 1. Fetch Data in Parallel ---
    print(f"\n--- 📊 [{time.strftime('%H:%M:%S')}] Fetching YouTube Data Concurrently for Video ID: {video_id} ---")
    fetch_start_time = time.time()
    data = { # Initialize with default error messages
        "comments": "Error: Data not fetched.",
        "captions": "Error: Data not fetched.",
        "analytics": "Error: Data not fetched.",
        "public_stats": "Error: Data not fetched."
    }
    fetch_errors = []

    # Define fetch operations (lambdas now just return the function to call)
    fetch_ops = {
        "comments": lambda: youtube_toolkit.get_comments(url=video_url, user_id=user_id, max_results=50),
        "captions": lambda: youtube_toolkit.get_captions(url=video_url, user_id=user_id),
        "public_stats": lambda: youtube_toolkit.get_public_video_stats(url=video_url, user_id=user_id),
        "analytics": lambda: youtube_toolkit.get_video_analytics(url=video_url, user_id=user_id) # Private data
    }

    import random
    def _fetch_data_item(key: str, fetch_func, max_retries=3, base_delay=0.7, jitter=0.3):
        op_start_time = time.time()
        item_name = key.replace('_', ' ')
        attempt = 0
        while attempt <= max_retries:
            try:
                if attempt > 0:
                    print(f"  ⏳ Retrying fetch for {item_name} (attempt {attempt+1}/{max_retries+1})...")
                result = fetch_func()
                op_duration = time.time() - op_start_time
                # Log success/preview, handle potential "Error:" prefixes from toolkit
                if isinstance(result, str) and result.startswith("Error:"):
                    print(f"  ⚠️ Warning fetching {item_name} ({op_duration:.2f}s): {result}")
                    # Retry on transient errors
                    if ("quota" in result.lower() or "rate limit" in result.lower() or "temporarily unavailable" in result.lower()) and attempt < max_retries:
                        delay = base_delay * (2 ** attempt) + random.uniform(0, jitter)
                        time.sleep(delay)
                        attempt += 1
                        continue
                    return key, result, f"{key}: {result}"
                elif isinstance(result, str) and key in ["comments", "captions"]:
                    print(f"  ✅ {item_name.capitalize()} fetched successfully ({op_duration:.2f}s) (Preview: {result[:60]}...).")
                else:
                    print(f"  ✅ {item_name.capitalize()} fetched successfully ({op_duration:.2f}s).")
                return key, result, None
            except Exception as e:
                op_duration = time.time() - op_start_time
                error_str = f"Exception fetching {item_name}: {str(e)}"
                print(f"  ❌ {error_str} ({op_duration:.2f}s)")
                # Retry on transient errors
                if attempt < max_retries:
                    delay = base_delay * (2 ** attempt) + random.uniform(0, jitter)
                    time.sleep(delay)
                    attempt += 1
                    continue
                return key, f"Error: {error_str}", error_str
        # Fallback if all retries failed
        return key, f"Error: {item_name} failed after {max_retries+1} attempts", f"{key}: failed after retries"


    # Use ThreadPoolExecutor for concurrent I/O operations
    # In high-throughput prod, consider reusing a global executor, but per-call is safest for most APIs
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(fetch_ops), thread_name_prefix="yt-fetch") as executor:
        future_to_key = {executor.submit(_fetch_data_item, key, func): key for key, func in fetch_ops.items()}
        for future in concurrent.futures.as_completed(future_to_key):
            key = future_to_key[future]
            try:
                res_key, res_data, res_error = future.result()
                data[res_key] = res_data
                if res_error:
                    fetch_errors.append(res_error)
            except Exception as exc:
                error_str = f"Critical error fetching {key}: {exc}"
                print(f"  💥 {error_str}")
                data[key] = f"Error: {error_str}"
                fetch_errors.append(error_str)
    # Note: ThreadPoolExecutor context manager ensures threads are cleaned up properly.


    fetch_duration = time.time() - fetch_start_time
    if not fetch_errors:
        print(f"✅ All data fetching tasks completed in {fetch_duration:.2f}s.")
    else:
        print(f"⚠️ Data fetching completed with {len(fetch_errors)} error(s) in {fetch_duration:.2f}s. Errors: {fetch_errors}")
        # Errors are already printed individually by _fetch_data_item
    # Optionally: send metrics/logs to external monitoring here

    print("--------------------------------\n")


    # --- 2. Construct Agent Input ---
    print(f"--- 📝 [{time.strftime('%H:%M:%S')}] Constructing Agent Input ---")
    # Use the fetched data, including any error messages captured
    agent_input = f"""Analyze the YouTube video based on the provided data.
Video URL: {video_url}
Video ID: {video_id}

Public Video Statistics (Data API):
{data['public_stats']}

Detailed Private Analytics (Analytics API - requires owner permission):
{data['analytics']}

Video Captions/Transcript:
{data['captions']}

Video Comments:
{data['comments']}

Please perform a comprehensive analysis following the JSON format specified in your instructions. Focus on extracting insights even if some data points contain errors (e.g., analyze captions and comments even if analytics failed)."""
    # print(f"Agent Input Preview:\n{agent_input[:500]}...\n") # Uncomment for debugging

    # --- 3. Run Agent Analysis ---
    print(f"\n--- 🤖 [{time.strftime('%H:%M:%S')}] Calling YouTube Agent (Model: {youtube_agent.model.id}) ---")
    agent_start_time = time.time()
    ai_analysis_dict = None
    raw_agent_response = None # Store the raw response for debugging

    try:
        analysis_result = youtube_agent.run(
            agent_input,
            stream=False # Expecting a single structured response
        )
        raw_agent_response = analysis_result # Keep raw response before parsing
        agent_duration = time.time() - agent_start_time
        print(f"Agent analysis completed in {agent_duration:.2f}s.")

        # --- 4. Parse Agent Response ---
        print(f"\n--- 📄 [{time.strftime('%H:%M:%S')}] Parsing Agent Response ---")
        parsing_start_time = time.time()

        # Handle different possible response types from agno Agent.run
        if isinstance(analysis_result, YouTubeAnalysisResponse):
            print("Agent returned the expected Pydantic model.")
            ai_analysis_dict = analysis_result.model_dump()
        elif hasattr(analysis_result, 'content'): # Handle Agno RunResponse object
            print("Agent returned a RunResponse object. Extracting content.")
            content = analysis_result.content
            raw_agent_response = content # Update raw response to the actual content
            if isinstance(content, YouTubeAnalysisResponse):
                 ai_analysis_dict = content.model_dump()
                 print("Extracted Pydantic model from RunResponse content.")
            elif isinstance(content, dict):
                 # Attempt to validate dict against Pydantic model for consistency
                 try:
                     validated_model = YouTubeAnalysisResponse(**content)
                     ai_analysis_dict = validated_model.model_dump()
                     print("Extracted dict from RunResponse content and validated with Pydantic.")
                 except Exception as pydantic_error:
                     print(f"⚠️ Extracted dict from RunResponse, but failed Pydantic validation: {pydantic_error}")
                     ai_analysis_dict = {"error": "Agent returned dict, but failed validation", "raw_response": content}
            elif isinstance(content, str):
                 print("RunResponse content is a string. Attempting to parse as JSON.")
                 try:
                     parsed_json = json.loads(content)
                     # Attempt to validate parsed JSON against Pydantic model
                     validated_model = YouTubeAnalysisResponse(**parsed_json)
                     ai_analysis_dict = validated_model.model_dump()
                     print("Parsed JSON string from RunResponse content and validated with Pydantic.")
                 except json.JSONDecodeError:
                     print("❌ Failed to parse JSON string from RunResponse content.")
                     ai_analysis_dict = {"error": "Agent returned non-JSON string", "raw_response": content}
                 except Exception as pydantic_error:
                     print(f"⚠️ Parsed JSON, but failed Pydantic validation: {pydantic_error}")
                     ai_analysis_dict = {"error": "Agent returned JSON, but failed validation", "raw_response": content}
            else:
                 print(f"❌ Unexpected content type in RunResponse: {type(content)}")
                 ai_analysis_dict = {"error": "Unexpected agent response content type", "raw_response": str(content)}
        elif isinstance(analysis_result, dict):
             print("Agent returned a dictionary directly. Validating with Pydantic.")
             try:
                 validated_model = YouTubeAnalysisResponse(**analysis_result)
                 ai_analysis_dict = validated_model.model_dump()
                 print("Validated dictionary with Pydantic.")
             except Exception as pydantic_error:
                 print(f"⚠️ Agent returned dict, but failed Pydantic validation: {pydantic_error}")
                 ai_analysis_dict = {"error": "Agent returned dict, but failed validation", "raw_response": analysis_result}
        elif isinstance(analysis_result, str):
             print("Agent returned a raw string. Attempting to parse as JSON and validate.")
             try:
                 parsed_json = json.loads(analysis_result)
                 validated_model = YouTubeAnalysisResponse(**parsed_json)
                 ai_analysis_dict = validated_model.model_dump()
                 print("Parsed and validated raw string response.")
             except json.JSONDecodeError:
                 print("❌ Failed to parse agent's string response as JSON.")
                 ai_analysis_dict = {"error": "Failed to parse agent response string", "raw_response": analysis_result}
             except Exception as pydantic_error:
                 print(f"⚠️ Parsed JSON string, but failed Pydantic validation: {pydantic_error}")
                 ai_analysis_dict = {"error": "Agent returned JSON string, but failed validation", "raw_response": analysis_result}
        else:
            print(f"❌ Agent returned an unexpected type: {type(analysis_result)}")
            ai_analysis_dict = {"error": "Unexpected agent response type", "raw_response": str(analysis_result)}

        parsing_duration = time.time() - parsing_start_time
        if ai_analysis_dict and "error" not in ai_analysis_dict:
            print(f"✅ Successfully parsed agent response in {parsing_duration:.2f}s.")
            # print(json.dumps(ai_analysis_dict, indent=2)) # Uncomment for full output debug
        elif ai_analysis_dict:
            print(f"⚠️ Parsed response contains an error: {ai_analysis_dict.get('error')}")
            # print(f"Raw Response causing error:\n{raw_agent_response}") # Uncomment for debugging errors
        else:
            print(f"❌ Failed to parse agent response after {parsing_duration:.2f}s.")
            # print(f"Raw Response causing failure:\n{raw_agent_response}") # Uncomment for debugging errors


    except Exception as agent_error:
        agent_duration = time.time() - agent_start_time
        print(f"❌ Error during agent execution or response parsing after {agent_duration:.2f}s: {agent_error}")
        ai_analysis_dict = {"error": f"Agent execution/parsing failed: {str(agent_error)}", "raw_response": str(raw_agent_response)}

    print("---------------------------\n")

    # --- 5. Store Analysis ---
    storage_error = None # Track storage status separately
    if ai_analysis_dict and "error" not in ai_analysis_dict:
        print(f"--- 💾 [{time.strftime('%H:%M:%S')}] Storing Analysis to Convex ---")
        storage_start_time = time.time()
        # Prepare payload, ensuring essential metadata is present
        analysis_data_payload = {
            "aiAnalysis": ai_analysis_dict,
            "metadata": {
                "videoId": video_id,
                "userId": user_id,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), # ISO 8601 UTC format
                "videoUrl": video_url,
                "agentModel": youtube_agent.model.id,
                "analysisDurationSeconds": round(time.time() - start_time, 2)
            },
            # Include raw data used for analysis for potential review
            "rawData": {
                "publicStats": data['public_stats'],
                "analytics": data['analytics'],
                "captions": data['captions'],
                "comments": data['comments']
            }
        }
        print(f"Storing analysis for Video ID: {video_id}, User ID: {user_id}")

        try:
            response = store_video_analysis(
                user_id=user_id,
                video_id=video_id,
                analysis_data=analysis_data_payload # Send the whole payload
            )

            storage_duration = time.time() - storage_start_time
            if response and response.get("success"):
                print(f"✅ Successfully stored analysis in Convex in {storage_duration:.2f}s.")
            else:
                storage_error = response.get("message", "Unknown Convex error during storage")
                print(f"❌ Error storing analysis in Convex: {storage_error}")

        except Exception as store_exception:
            storage_duration = time.time() - storage_start_time
            storage_error = f"Exception storing to Convex: {str(store_exception)}"
            print(f"❌ {storage_error} (occurred after {storage_duration:.2f}s)")

    elif ai_analysis_dict and "error" in ai_analysis_dict:
        print(f"--- ⚠️ Skipping storage due to analysis error: {ai_analysis_dict['error']} ---")
    else:
        print("--- ⚠️ Skipping storage: No valid analysis dictionary was produced. ---")

    total_duration = time.time() - start_time
    print("\n-----------------------------")
    print(f"🏁 YouTube analysis process finished in {total_duration:.2f}s!")

    # Construct final return value
    final_result = ai_analysis_dict if ai_analysis_dict else {}
    # Ensure essential context is always returned, especially on error
    final_result["video_url"] = video_url
    final_result["video_id"] = video_id # Already defined
    final_result["user_id"] = user_id
    if storage_error:
        final_result["storage_error"] = storage_error # Add storage error if it occurred

    # If the primary result is missing but we had an error earlier, ensure error is present
    if "error" not in final_result and (fetch_errors or not ai_analysis_dict or (ai_analysis_dict and "error" in ai_analysis_dict)):
         # Consolidate potential error sources
         existing_error = ai_analysis_dict.get("error") if ai_analysis_dict else None
         if existing_error:
             final_result["error"] = existing_error
         elif fetch_errors:
             final_result["error"] = f"Data fetching failed for: {', '.join([e.split(':')[0] for e in fetch_errors])}"
         else:
             final_result["error"] = "Analysis failed or produced no result."
         # Include raw response if available and an error occurred during parsing/validation
         if ai_analysis_dict and "raw_response" in ai_analysis_dict and "error" in final_result:
             final_result["raw_response_on_error"] = ai_analysis_dict["raw_response"]


    return final_result


# --- Main Execution Block ---
def main():
    """
    Runs a test execution of the YouTube agent with a predefined video URL
    and user ID. Prints the result or any errors encountered.
    """
    # Consider making the test URL and user ID configurable via args or env vars
    test_video_url = "https://www.youtube.com/watch?v=hWpUNxVcpWk"
    # Use a test user ID (ensure this user has necessary permissions if testing private analytics)
    test_user_id = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1" # Example User ID

    print("--- Starting YouTube Agent Test Run ---")
    try:
        result = run_youtube_agent(video_url=test_video_url, user_id=test_user_id)

        print("\n--- YouTube Agent Test Result ---")
        # Use ensure_ascii=False for potentially non-ASCII characters in analysis
        print(json.dumps(result, indent=2, ensure_ascii=False))

        if "error" in result:
            print(f"\n⚠️ Test run completed with error: {result['error']}")
        elif "storage_error" in result:
            print(f"\n⚠️ Test run completed, but failed to store results: {result['storage_error']}")
        else:
            print("\n✅ Test run completed successfully.")

    except Exception as e:
        print(f"\n❌ Critical error during main execution: {e}")
        import traceback
        traceback.print_exc() # Print full traceback for critical errors

if __name__ == "__main__":
    main()
