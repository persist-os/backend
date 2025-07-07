"""
Instagram Activity Analysis Agent

This module provides functionality to analyze Instagram user activity using the Gemini model.
It processes activity data to generate insights about posting patterns and content distribution.
"""

import json
from typing import Dict, Any
from .utils.agent_utils import create_instagram_agent
from .utils.activity_utils import validate_activity_data, log_activity_data


# Create and configure the Instagram activity analysis agent
instagram_activity_agent = create_instagram_agent(
    name="Instagram Activity Analysis Agent",
    prompt_key="instagram_activity",
    response_model=None,  # No response model for this agent
    parse_response=False,
    debug_mode=True
)


async def analyze_instagram_activity(activity_data: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze Instagram activity data and return insights."""
    log_activity_data(activity_data, "Received")
    
    # Validate the data while preserving media distribution
    validated_data = validate_activity_data(activity_data)
    log_activity_data(validated_data, "Validated")
    
    # Return the analysis with data only under content key
    return {
        "content": validated_data
    } 