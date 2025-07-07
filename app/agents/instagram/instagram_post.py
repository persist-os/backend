"""
Instagram Post Analysis Agent

This module provides functionality to analyze Instagram posts using the Gemini model.
It processes post data and metrics to generate insights about the post's performance.
"""

import json
import string
from typing import Dict, Any, Optional
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import MediaDataAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Load prompt templates for agent description and instructions
post_prompts = load_prompts("instagram_posts")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram post analysis agent without response_model
instagram_post_agent = Agent(
    name="Instagram Post Analysis Agent",
    model=Gemini(
        id="gemini-2.5-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    # Remove response_model to prevent schema validation issues
    description=post_prompts["description"],
    instructions=post_prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=False,
    parse_response=False  # Disable automatic parsing
)

def clean_response_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Clean response data by removing additionalProperties fields that cause validation errors.
    """
    if not isinstance(data, dict):
        return data
    
    cleaned = {}
    for key, value in data.items():
        # Skip additionalProperties fields
        if key == "additionalProperties":
            continue
        # Recursively clean nested dictionaries
        if isinstance(value, dict):
            cleaned[key] = clean_response_data(value)
        elif isinstance(value, list):
            cleaned[key] = [clean_response_data(item) if isinstance(item, dict) else item for item in value]
        else:
            cleaned[key] = value
    
    return cleaned

async def analyze_instagram_post(post_data: Dict[str, Any], media_type: Optional[str] = None, persona_data: Optional[Dict[str, Any]] = None) -> MediaDataAnalysis:
    """
    Analyze an Instagram post using the Gemini model.
    Args:
        post_data: Dictionary containing all post information (caption, comments, insights, etc.)
        media_type: The media type of the post (optional, for prompt clarity)
        persona_data: User's persona data for personalized analysis (optional)
    Returns:
        MediaDataAnalysis: Analysis of the Instagram post
    """
    # Prepare the input for the agent
    agent_input = f"""Analyze this Instagram post and provide insights in a clear, structured format.

Post Data: {json.dumps(post_data, indent=2)}
Media Type: {media_type}

{f"Creator Persona: {json.dumps(persona_data, indent=2)}" if persona_data else ""}

Please provide your analysis in JSON format with these required fields:
- content_type: Type of content (e.g., "image", "video", "carousel")
- engagement_metrics: Object containing engagement analysis
- performance_insights: Array of insight strings
- recommendations: Array of recommendation strings  
- summary: Overall analysis summary string
- content_themes: Array of theme strings
- engagement_patterns: Object containing pattern analysis
- key_phrases: Array of key phrase strings

Format the response as a clean JSON object without markdown formatting and without any additionalProperties fields."""
    
    try:
        # Run the agent with the formatted input (synchronous call)
        response = instagram_post_agent.run(agent_input, stream=False)
        
        # Get the response content as string
        response_text = None
        if hasattr(response, 'content'):
            response_text = response.content
        else:
            response_text = str(response)
        
        # Parse the JSON response
        if isinstance(response_text, str):
            # Try to extract JSON from the response
            try:
                # Look for JSON in the response
                start_idx = response_text.find('{')
                end_idx = response_text.rfind('}') + 1
                if start_idx >= 0 and end_idx > start_idx:
                    json_str = response_text[start_idx:end_idx]
                    response_data = json.loads(json_str)
                else:
                    # If no JSON found, try parsing the whole string
                    response_data = json.loads(response_text)
            except json.JSONDecodeError:
                # If JSON parsing fails, create a basic response
                response_data = {
                    "content_type": "unknown",
                    "engagement_metrics": {},
                    "performance_insights": ["Unable to parse response"],
                    "recommendations": ["Try analyzing again"],
                    "summary": f"Analysis failed: {response_text[:200]}...",
                    "content_themes": [],
                    "engagement_patterns": {},
                    "key_phrases": []
                }
        else:
            # If response is already a dict, use it directly
            response_data = response_text
        
        # Clean the response data to remove additionalProperties
        if isinstance(response_data, dict):
            cleaned_data = clean_response_data(response_data)
        else:
            cleaned_data = {}
        
        # Ensure all required fields are present with proper defaults
        default_data = {
            "content_type": "unknown",
            "engagement_metrics": {},
            "performance_insights": [],
            "recommendations": [],
            "summary": "Analysis completed",
            "content_themes": [],
            "engagement_patterns": {},
            "key_phrases": []
        }
        
        # Merge cleaned data with defaults
        final_data = {**default_data, **cleaned_data}
        
        # Create and return MediaDataAnalysis instance
        return MediaDataAnalysis(**final_data)
        
    except Exception as e:
        # If anything fails, return a basic response
        return MediaDataAnalysis(
            content_type="error",
            engagement_metrics={},
            performance_insights=[f"Analysis failed: {str(e)}"],
            recommendations=["Please try again"],
            summary=f"Error occurred during analysis: {str(e)}",
            content_themes=[],
            engagement_patterns={},
            key_phrases=[]
        )
