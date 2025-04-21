""" Youtube agent for analyzing YouTube videos and providing insights.

This agent analyzes Youtube videos and provides insights.

It uses the built in Agno tools for Youtube transcripts and a custom tool for getting Youtube comments.

It now uses the Google Gemini model via Vertex AI.

"""

import os
import requests  # Added
import json      # Added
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

class CommentAnalysis(BaseModel):
    commentSectionScore: int
    commentSectionScoreExplanation: str
    overallSentiment: int
    overallSentimentExplanation: str
    keyTakeaways: List[str]
    commonReactions: List[str]
    frequentWords: List[str]
    highPriority: List[str]
    questions: List[str]

class NarrativeAnalysis(BaseModel):
    narrativeScore: int
    narrativeScoreExplanation: str
    emotionalJourney: str
    storytellingTechniques: List[str]
    psychologicalHooks: List[str]
    pacingAndFlow: str

class OptimizationRecommendations(BaseModel):
    narrativeImprovements: str
    engagementEnhancements: str
    cognitiveFlowOptimizations: str

class CompetitiveEdge(BaseModel):
    uniqueStrengths: List[str]
    growthVectors: List[str]
    audienceConnection: str

class SuggestionsForNextVideos(BaseModel):
    recommendedTopics: List[str]
    potentialTitles: List[str]
    contentStyleEnhancements: str
    audienceTargeting: str
    innovationOpportunities: str

class YouTubeAnalysisResponse(BaseModel):
    mainTopics: List[str]
    contentType: str
    engagementTriggers: List[str]
    audienceReaction: CommentAnalysis
    narrativeAnalysis: NarrativeAnalysis
    optimizationRecommendations: OptimizationRecommendations
    competitiveEdge: CompetitiveEdge
    suggestionsForNextVideos: SuggestionsForNextVideos
    performanceScore: int
    performanceScoreExplanation: str


def load_youtube_prompts():
    """Load the required prompts for the YouTube agent."""
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"youtube/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
            raise
    return prompts



prompts = load_youtube_prompts()

# Initialize Gemini Client
credentials = get_credentials()
client = genai.Client(
    vertexai=True,
    project=GOOGLE_PROJECT_ID,
    location=GOOGLE_LOCATION,
    credentials=credentials
)

youtube_agent = Agent(
    name="YouTube Agent",
    model=Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=YouTubeAnalysisResponse,
    description=prompts['description'],
    instructions=prompts['instructions'],
    add_datetime_to_instructions=True,
    debug_mode=True
)


# Helper function to extract video ID
def get_video_id_from_url(url: str) -> Optional[str]:
    try:
        parsed_url = urlparse(url)
        if parsed_url.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
            if parsed_url.path == '/watch':
                return parse_qs(parsed_url.query).get('v', [None])[0]
            elif parsed_url.path.startswith('/embed/'):
                return parsed_url.path.split('/embed/')[1]
            elif parsed_url.path.startswith('/v/'):
                return parsed_url.path.split('/v/')[1]
        elif parsed_url.hostname == 'youtu.be':
            return parsed_url.path[1:]
    except Exception as e:
        print(f"Error parsing video ID from URL {url}: {e}")
    return None


def run_youtube_agent(video_url: str, user_id: str = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"):
    """
    Analyzes a YouTube video using captions, comments, and analytics data.

    Args:
        video_url (str): The URL of the YouTube video.
        user_id (str): The ID of the user requesting the analysis.

    Returns:
        dict: The analysis result dictionary, or an error dictionary.
    """
    print(f"\n▶️ Starting analysis for video: {video_url} (User: {user_id})")

    video_id = get_video_id_from_url(video_url)
    if not video_id:
        error_msg = f"❌ Error: Could not extract video ID from URL: {video_url}"
        print(error_msg)
        return {"error": error_msg}

    # Instantiate tools
    youtube_toolkit = YoutubeToolkit()

    # --- 1. Fetch Data ---
    print("\n--- 📊 Fetching YouTube Data ---")
    # Initialize variables for all data points
    comments, captions, analytics, public_stats = (
        "No comments found or error.",
        "No captions found or error.",
        "No analytics found or error.",
        "No public stats found or error."
    )
    try:
        # Fetch comments
        print("Fetching comments...")
        # Add specific error handling for scope issues if desired, otherwise keep general
        try:
            comments = youtube_toolkit.get_comments(url=video_url, user_id=user_id, max_results=50)
            print(f"Comments fetched (first 100 chars): {comments[:100]}...")
        except Exception as e:
            error_str = str(e)
            print(f"❌ Error fetching comments: {error_str}")
            comments = f"Error fetching comments: {error_str}" # Store error message

        # Fetch captions
        print("Fetching captions...")
        try:
            captions = youtube_toolkit.get_captions(url=video_url, user_id=user_id)
            print(f"Captions fetched (first 100 chars): {captions[:100]}...")
        except Exception as e:
            error_str = str(e)
            print(f"❌ Error fetching captions: {error_str}")
            captions = f"Error fetching captions: {error_str}" # Store error message

        # Fetch detailed private analytics (requires yt-analytics.readonly scope and ownership)
        print("Fetching detailed analytics (Analytics API)...")
        try:
            analytics = youtube_toolkit.get_video_analytics(url=video_url, user_id=user_id)
            print(f"Detailed analytics fetched: {analytics}")
        except Exception as e:
            error_str = str(e)
            print(f"❌ Error fetching detailed analytics: {error_str}")
            analytics = f"Error fetching detailed analytics: {error_str}" # Store error message

        # Fetch public video statistics (Data API)
        print("Fetching public video stats (Data API)...")
        try:
            public_stats = youtube_toolkit.get_public_video_stats(url=video_url, user_id=user_id)
            print(f"Public stats fetched: {public_stats}")
        except Exception as e:
            error_str = str(e)
            print(f"❌ Error fetching public stats: {error_str}")
            public_stats = f"Error fetching public stats: {error_str}" # Store error message


        print("✅ Data fetching complete.")

    except Exception as data_error: # Catch potential errors in the overall try block if needed
        print(f"❌ An unexpected error occurred during data fetching setup: {data_error}")
        # Ensure default error strings are used if something goes wrong before individual fetches
        comments = comments if comments != "No comments found or error." else f"Error: {str(data_error)}"
        captions = captions if captions != "No captions found or error." else f"Error: {str(data_error)}"
        analytics = analytics if analytics != "No analytics found or error." else f"Error: {str(data_error)}"
        public_stats = public_stats if public_stats != "No public stats found or error." else f"Error: {str(data_error)}"


    print("--------------------------------\n")

    # --- 2. Construct Agent Input ---
    agent_input = f"""Analyze the YouTube video based on the provided data.
Video URL: {video_url}

Public Video Statistics (Data API):
{public_stats}

Detailed Private Analytics (Analytics API - if available/authorized):
{analytics}

Video Captions/Transcript:
{captions}

Video Comments:
{comments}

Please perform a comprehensive analysis following the JSON format specified in your instructions."""

    # --- 3. Run Agent Analysis ---
    print("\n--- 🤖 Calling YouTube Agent ---")
    ai_analysis_dict = None
    try:
        # Use the agent to analyze (non-streaming) and get parsed response
        analysis_result = youtube_agent.run(
            agent_input,
            stream=False # Ensure non-streaming for structured output
        )
        print("Agent analysis completed.")

        # --- 4. Parse Agent Response ---
        print("\n--- 📄 Parsing Agent Response ---")
        if isinstance(analysis_result, YouTubeAnalysisResponse):
            print("Agent returned the expected Pydantic model.")
            ai_analysis_dict = analysis_result.model_dump()
        elif hasattr(analysis_result, 'content'): # Handle Agno RunResponse object
            print("Agent returned a RunResponse object. Extracting content.")
            content = analysis_result.content
            if isinstance(content, YouTubeAnalysisResponse):
                 ai_analysis_dict = content.model_dump()
                 print("Extracted Pydantic model from RunResponse content.")
            elif isinstance(content, dict):
                 ai_analysis_dict = content
                 print("Extracted dict from RunResponse content.")
            elif isinstance(content, str):
                 try:
                     ai_analysis_dict = json.loads(content)
                     print("Parsed JSON string from RunResponse content.")
                 except json.JSONDecodeError:
                     print("❌ Failed to parse JSON string from RunResponse content.")
                     ai_analysis_dict = {"error": "Agent returned non-JSON string", "raw_response": content}
            else:
                 print(f"❌ Unexpected content type in RunResponse: {type(content)}")
                 ai_analysis_dict = {"error": "Unexpected agent response content type", "raw_response": str(content)}
        elif isinstance(analysis_result, dict):
             print("Agent returned a dictionary directly.")
             ai_analysis_dict = analysis_result
        elif isinstance(analysis_result, str):
             print("Agent returned a raw string. Attempting to parse as JSON.")
             try:
                 ai_analysis_dict = json.loads(analysis_result)
             except json.JSONDecodeError:
                 print("❌ Failed to parse agent's string response as JSON.")
                 ai_analysis_dict = {"error": "Failed to parse agent response string", "raw_response": analysis_result}
        else:
            print(f"❌ Agent returned an unexpected type: {type(analysis_result)}")
            ai_analysis_dict = {"error": "Unexpected agent response type", "raw_response": str(analysis_result)}

        # Optionally print the parsed dictionary
        if ai_analysis_dict and "error" not in ai_analysis_dict:
            print("✅ Successfully parsed agent response:")
            # print(json.dumps(ai_analysis_dict, indent=2)) # Uncomment for full output
        elif ai_analysis_dict:
            print(f"Parsed response contains an error: {ai_analysis_dict.get('error')}")

    except Exception as agent_error:
        print(f"❌ Error during agent execution or response parsing: {agent_error}")
        ai_analysis_dict = {"error": f"Agent execution failed: {str(agent_error)}"}

    print("---------------------------\n")

    # --- 5. Store Analysis ---
    if ai_analysis_dict and "error" not in ai_analysis_dict: # Only store if analysis was successful
        print(f"--- 💾 Storing Analysis to Convex ---")
        analysis_data_payload = {
            "aiAnalysis": ai_analysis_dict,
            "metadata": {
                "videoId": video_id,
                "userId": user_id, # Use the actual user_id passed to the function
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()) # Use UTC time
            }
        }
        print(f"Video ID: {video_id}, User ID: {user_id}")

        try:
            response = store_video_analysis(
                user_id=user_id, # Use the actual user_id
                video_id=video_id,
                analysis_data=analysis_data_payload
            )

            if response and response.get("success"):
                print(f"✅ Successfully stored analysis in Convex.")
            else:
                error_message = response.get("message", "Unknown Convex error")
                print(f"❌ Error storing analysis in Convex: {error_message}")
                # Optionally add Convex error to the returned dict
                ai_analysis_dict["storage_error"] = error_message

        except Exception as store_error:
            print(f"❌ Exception while storing to Convex: {str(store_error)}")
            # Optionally add storage exception to the returned dict
            ai_analysis_dict["storage_error"] = f"Exception: {str(store_error)}"
    else:
        print("--- ⚠️ Skipping storage due to previous errors ---")

    print("\n-----------------------------")
    print("🏁 YouTube analysis process finished!")
    return ai_analysis_dict if ai_analysis_dict else {"error": "Analysis could not be completed."}


def main():
    try:
        print("Starting YouTube agent test...")
        result = run_youtube_agent("https://www.youtube.com/watch?v=hWpUNxVcpWk")
        print("YouTube agent test completed successfully!")
    except Exception as e:
        print(f"Error in main function: {e}")

if __name__ == "__main__":
    main()
