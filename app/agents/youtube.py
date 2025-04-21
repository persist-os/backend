# """ Youtube agent for analyzing YouTube videos and providing insights.
#
# This agent analyzes Youtube videos and provides insights.
#
# It uses the built in Agno tools for Youtube transcripts and a custom tool for getting Youtube comments.
#
# It now uses the Google Gemini model via Vertex AI.
#
# """
#
# import os
# import requests  # Added
# import json      # Added
# from urllib.parse import urlparse, parse_qs # Added
# from google import genai
# from app.utility import (
#     load_prompt
# )
# from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
# from app.utility.google_credentials import get_credentials
# from agno.agent import Agent
# from agno.models.google import Gemini
# from convex import ConvexClient  # Add this import
# from app.convex_toolkit.api.youtube_convex import store_video_analysis # Import the proper toolkit function
#
# from typing import List, Optional
# from app.youtube_toolkit import YoutubeToolkit
# from pydantic import BaseModel
# import time
#
# class CommentAnalysis(BaseModel):
#     commentSectionScore: int
#     commentSectionScoreExplanation: str
#     overallSentiment: int
#     overallSentimentExplanation: str
#     keyTakeaways: List[str]
#     commonReactions: List[str]
#     frequentWords: List[str]
#     highPriority: List[str]
#     questions: List[str]
#
# class NarrativeAnalysis(BaseModel):
#     narrativeScore: int
#     narrativeScoreExplanation: str
#     emotionalJourney: str
#     storytellingTechniques: List[str]
#     psychologicalHooks: List[str]
#     pacingAndFlow: str
#
# class OptimizationRecommendations(BaseModel):
#     narrativeImprovements: str
#     engagementEnhancements: str
#     cognitiveFlowOptimizations: str
#
# class CompetitiveEdge(BaseModel):
#     uniqueStrengths: List[str]
#     growthVectors: List[str]
#     audienceConnection: str
#
# class SuggestionsForNextVideos(BaseModel):
#     recommendedTopics: List[str]
#     potentialTitles: List[str]
#     contentStyleEnhancements: str
#     audienceTargeting: str
#     innovationOpportunities: str
#
# class YouTubeAnalysisResponse(BaseModel):
#     mainTopics: List[str]
#     contentType: str
#     engagementTriggers: List[str]
#     audienceReaction: CommentAnalysis
#     narrativeAnalysis: NarrativeAnalysis
#     optimizationRecommendations: OptimizationRecommendations
#     competitiveEdge: CompetitiveEdge
#     suggestionsForNextVideos: SuggestionsForNextVideos
#     performanceScore: int
#     performanceScoreExplanation: str
#
#
# def load_youtube_prompts():
#     """Load the required prompts for the YouTube agent."""
#     required_prompts = ['description', 'instructions']
#     prompts = {}
#     for prompt_name in required_prompts:
#         try:
#             prompts[prompt_name] = load_prompt(f"youtube/{prompt_name}")
#             print(f"Loaded prompt: {prompt_name}")
#         except FileNotFoundError as e:
#             print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/youtube/")
#             raise
#     return prompts
#
#
#
# prompts = load_youtube_prompts()
#
# # Initialize Gemini Client
# credentials = get_credentials()
# client = genai.Client(
#     vertexai=True,
#     project=GOOGLE_PROJECT_ID,
#     location=GOOGLE_LOCATION,
#     credentials=credentials
# )
#
# youtube_agent = Agent(
#     name="YouTube Agent",
#     model=Gemini(
#         id="gemini-2.0-flash",
#         vertexai=True,
#         project_id=GOOGLE_PROJECT_ID,
#         location=GOOGLE_LOCATION,
#         client=client
#     ),
#     response_model=YouTubeAnalysisResponse,
#     show_tool_calls=True,
#     description=prompts['description'],
#     instructions=prompts['instructions'],
#     add_datetime_to_instructions=True,
#     debug_mode=True
# )
#
#
# # Helper function to extract video ID
# def get_video_id_from_url(url: str) -> Optional[str]:
#     try:
#         parsed_url = urlparse(url)
#         if parsed_url.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
#             if parsed_url.path == '/watch':
#                 return parse_qs(parsed_url.query).get('v', [None])[0]
#             elif parsed_url.path.startswith('/embed/'):
#                 return parsed_url.path.split('/embed/')[1]
#             elif parsed_url.path.startswith('/v/'):
#                 return parsed_url.path.split('/v/')[1]
#         elif parsed_url.hostname == 'youtu.be':
#             return parsed_url.path[1:]
#     except Exception as e:
#         print(f"Error parsing video ID from URL {url}: {e}")
#     return None
#
# # Configure Convex client (this should use the correct deployment URL)
# # This URL should be your actual Convex deployment URL, not localhost!
# convex_client = ConvexClient("https://forward-barracuda-639.convex.cloud")
#
# def run_youtube_agent(video_url: str, user_id: str = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"):
#     print(f"\nAnalyzing video: {video_url}")
#
#     video_id = get_video_id_from_url(video_url)
#     if not video_id:
#         print(f"Error: Could not extract video ID from URL: {video_url}")
#         return
#
#     # Instantiate tools
#     youtube_tools = YoutubeToolkit()
#     youtube_comment_tools = YoutubeToolkit()
#
#     video_data_str = "Could not retrieve video data."
#     timestamps_str = "Could not retrieve timestamps."
#     comments_str = "Could not retrieve comments."
#
#     try:
#         print("\n--- Fetching YouTube Data ---")
#         # 1. Get Video Data
#         try:
#             video_data = youtube_tools.get_youtube_video_data(url=video_url)
#             video_data_str = str(video_data) # Convert Pydantic model or dict to string
#             print(f"Video Data: Retrieved successfully.")
#         except Exception as e:
#             print(f"Error fetching video data: {e}")
#             video_data_str = f"Error fetching video data: {e}"
#
#         # 2. Get Timestamps
#         try:
#             timestamps = youtube_tools.get_video_timestamps(url=video_url)
#             timestamps_str = str(timestamps) # Convert list or dict to string
#             print(f"Timestamps: Retrieved successfully.")
#         except Exception as e:
#             print(f"Error fetching timestamps: {e}")
#             timestamps_str = f"Error fetching timestamps: {e}"
#
#         # 3. Get Comments
#         try:
#             comments = youtube_comment_tools.get_comments(url=video_url, user_id=user_id, max_results=30)
#             comments_str = str(comments) # Convert list or dict to string
#             print(f"Comments: Retrieved successfully for user '{user_id}'.")
#         except Exception as e:
#             print(f"Error fetching comments: {e}")
#             comments_str = f"Error fetching comments for user '{user_id}': {e}"
#
#         print("---------------------------\n")
#
#         # Construct the prompt with fetched data
#         agent_input = f"""Analyze this video: {video_url}
#
# Here is the data retrieved from the tools:
#
# Video Data:
# {video_data_str}
#
# Timestamps:
# {timestamps_str}
#
# Comments:
# {comments_str}
#
# Please perform the analysis based on this data and follow the JSON format specified in your instructions."""
#
#         print("\n--- Calling YouTube Agent ---")
#         # Use the agent to analyze (non-streaming) and get parsed response
#         analysis_result = None
#         try:
#             # Changed stream to False to get parsed response_model
#             analysis_result = youtube_agent.run(
#                 agent_input,
#                 stream=False
#             )
#             print("Agent analysis completed.")
#         except Exception as agent_error:
#             print(f"Error during agent execution: {agent_error}")
#             # Optionally decide if you want to proceed without AI analysis
#             analysis_result = None # Ensure it's None if agent run fails
#
#         # --- Debugging agent response type ---
#         print(f"Type of analysis_result: {type(analysis_result)}")
#         # --------------------------------------
#
#         print("\n--- Agent Response ---")
#         if isinstance(analysis_result, YouTubeAnalysisResponse):
#             print(analysis_result.model_dump_json(indent=2))
#             ai_analysis_dict = analysis_result.model_dump()
#         elif hasattr(analysis_result, 'content') and analysis_result.content:
#             # Handle RunResponse object from Agno
#             print(f"Extracting data from RunResponse object")
#             if hasattr(analysis_result.content, 'model_dump'):
#                 # If content is a Pydantic model
#                 ai_analysis_dict = analysis_result.content.model_dump()
#                 print(json.dumps(ai_analysis_dict, indent=2))
#             else:
#                 # If content is raw data
#                 print(f"Raw response content: {analysis_result.content}")
#                 try:
#                     if isinstance(analysis_result.content, str):
#                         ai_analysis_dict = json.loads(analysis_result.content)
#                     else:
#                         ai_analysis_dict = analysis_result.content
#                 except json.JSONDecodeError:
#                     print("Failed to parse content as JSON")
#                     ai_analysis_dict = {"error": "Failed to parse content", "raw_response": str(analysis_result.content)}
#         elif isinstance(analysis_result, (dict, str)):
#              print(f"Agent returned raw data (parsing might have failed):\n{analysis_result}")
#              # Attempt to parse if it's a string that looks like JSON
#              if isinstance(analysis_result, str):
#                  try:
#                      ai_analysis_dict = json.loads(analysis_result)
#                  except json.JSONDecodeError:
#                      print("Failed to parse agent's string response as JSON.")
#                      ai_analysis_dict = {"error": "Failed to parse agent response", "raw_response": analysis_result}
#              else:
#                  ai_analysis_dict = analysis_result # It's already a dict
#         else:
#             print("Agent did not return a valid analysis.")
#             print(f"Available attributes on response: {dir(analysis_result)}")
#             # Try to extract any useful data from the object
#             ai_analysis_dict = {}
#             for attr in ['json', 'data', 'result', 'response', 'output']:
#                 if hasattr(analysis_result, attr):
#                     value = getattr(analysis_result, attr)
#                     print(f"Found attribute '{attr}': {value}")
#                     if value:
#                         try:
#                             if isinstance(value, str):
#                                 ai_analysis_dict = json.loads(value)
#                             elif hasattr(value, 'model_dump'):
#                                 ai_analysis_dict = value.model_dump()
#                             else:
#                                 ai_analysis_dict = value
#                             break
#                         except:
#                             pass
#
#             if not ai_analysis_dict:
#                 ai_analysis_dict = {"error": "No valid analysis extracted", "object_type": str(type(analysis_result))}
#
#         print("\n--------------------")
#
#         # Prepare only essential analysis data for storage to reduce payload size
#         analysis_data_payload = {
#             "aiAnalysis": ai_analysis_dict,
#             "metadata": {
#                 "videoId": video_id,
#                 "userId": user_id,
#                 "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
#             }
#         }
#
#         print(f"--- Storing Analysis to Convex ---")
#         print(f"Video ID: {video_id}")
#         print(f"User ID: {user_id}")
#
#         # Clean implementation to store data in Convex using the toolkit
#         try:
#             # Use the proper toolkit function to store data
#             response = store_video_analysis(
#                 user_id=user_id,
#                 video_id=video_id,
#                 analysis_data=analysis_data_payload
#             )
#
#             # Check the response and handle errors properly
#             if response and response.get("success"):
#                 print(f"✅ Successfully stored analysis in Convex")
#             else:
#                 error_message = response.get("message", "Unknown error")
#                 print(f"❌ Error from Convex: {error_message}")
#
#         except Exception as e:
#             print(f"❌ Error storing to Convex: {str(e)}")
#
#         print("-----------------------------")
#         print("YouTube analysis complete!")
#         return ai_analysis_dict
#
#     except Exception as e:
#         # Catch errors from initial data fetching phase or other unexpected issues
#         print(f"An overall error occurred in run_youtube_agent for video {video_url}: {str(e)}")
#
# def main():
#     try:
#         print("Starting YouTube agent test...")
#         result = run_youtube_agent("https://youtu.be/E3Yjx0fFeaA")
#         print("YouTube agent test completed successfully!")
#     except Exception as e:
#         print(f"Error in main function: {e}")
#
# if __name__ == "__main__":
#     main()
