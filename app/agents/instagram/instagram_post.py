"""
Instagram Post Analysis Agent

This module provides functionality to analyze Instagram posts using the Gemini model.
It processes post data and metrics to generate insights about the post's performance.
"""

import json
from typing import Dict, Any, Optional
from app.models.instagram_models import MediaDataAnalysis
from .utils.agent_utils import create_instagram_agent, clean_response_data, extract_json_from_response, get_agent_response_content


# Create and configure the Instagram post analysis agent
instagram_post_agent = create_instagram_agent(
    name="Instagram Post Analysis Agent",
    prompt_key="instagram_posts",
    parse_response=False,  # Disable automatic parsing
    debug_mode=False
)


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
        # Run the agent with the formatted input
        response = instagram_post_agent.run(agent_input, stream=False)
        
        # Get the response content as string
        response_text = get_agent_response_content(response)
        
        # Parse the JSON response
        response_data = extract_json_from_response(response_text)
        
        # Clean the response data to remove additionalProperties
        cleaned_data = clean_response_data(response_data) if response_data else {}
        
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
