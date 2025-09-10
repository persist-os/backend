"""
InsightTeam - Multi-Agent Orchestration for Ambient Insights

Coordinates specialized insight agents (Connection, Reminder, Trend, Gap) using Agno's Team functionality.
Follows the Smart Notes pattern for team setup and agent coordination.
"""

import logging
import json
from typing import Dict, Any, Optional

from agno.team import Team
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
from app.models.ambient_insights_models import AmbientInsightsResponse
from app.agents.ambient_insights.agents import (
    connection_agent,
    reminder_agent,
    trend_agent,
    gap_agent
)

logger = logging.getLogger(__name__)

# Load team prompts
TEAM_DESCRIPTION = load_prompt("insight_team/description")
TEAM_INSTRUCTIONS = load_prompt("insight_team/instructions")

# Create the team model for routing
team_gemini_model = Gemini(
    id="gemini-2.0-flash",
    vertexai=True,
    project_id=GOOGLE_PROJECT_ID,
    location=GOOGLE_LOCATION,
    client=get_gemini_flash_client(),
)

# Set up the team with all 4 agents
insight_team = Team(
    members=[
        connection_agent,
        reminder_agent,
        trend_agent,
        gap_agent
    ],
    mode="route",
    name="Ambient Insights Team",
    description=TEAM_DESCRIPTION,
    instructions=TEAM_INSTRUCTIONS,
    model=team_gemini_model,
    enable_agentic_context=True,
    share_member_interactions=True,
)


class InsightTeam:
    """
    Multi-agent orchestration system for ambient insights.
    
    Coordinates four specialized agents using Agno's Team functionality
    while maintaining backward compatibility with the existing system.
    """
    
    def __init__(self):
        """Initialize the InsightTeam using the pre-configured team."""
        self.team = insight_team
        logger.info("Initialized InsightTeam with 4 specialized agents")
    
    def _format_user_message(self, user_data: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """
        Format user data as a message for the team routing system.
        
        Args:
            user_data (Dict[str, Any]): User context data
            user_id (str): User ID
            
        Returns:
            Dict[str, Any]: Formatted message for team processing
        """
        user_data_json = json.dumps(user_data, default=str)
        
        message_content = (
            f"=== BEGIN USER DATA JSON ===\n{user_data_json}\n=== END USER DATA JSON ===\n\n"
            "Analyze the user data above and route to the most appropriate specialized agent for "
            "generating personalized, actionable insights. Consider the data richness, patterns, "
            "and what type of insights would be most valuable for this user."
        )
        
        return {
            "role": "user",
            "content": message_content,
            "user_id": user_id
        }
    
    def _handle_team_response(self, response):
        """
        Handle the team response, returning the response object directly if it's already structured.
        
        Args:
            response: Team response object
            
        Returns:
            AmbientInsightsResponse or str: Response object or text content
        """
        # If it's already an AmbientInsightsResponse object, return it directly
        if hasattr(response, 'status') and hasattr(response, 'insights'):
            return response
        
        # Otherwise, extract text content for parsing
        if hasattr(response, 'content'):
            return response.content
        elif hasattr(response, 'text'):
            return response.text
        elif hasattr(response, 'get_content_as_string'):
            return response.get_content_as_string()
        else:
            return str(response)
    
    async def generate_insights(self, user_data: Dict[str, Any], user_id: str) -> AmbientInsightsResponse:
        """
        Generate insights using the multi-agent team approach.
        
        Args:
            user_data (Dict[str, Any]): User context data
            user_id (str): User ID
            
        Returns:
            AmbientInsightsResponse: Generated insights from the selected specialized agent
        """
        try:
            # Format the message for team routing
            message = self._format_user_message(user_data, user_id)
            
            # Run the team with explicit error handling
            logger.debug(f"Running InsightTeam for user {user_id}")
            result = self.team.run(message, stream=False)
            
            # Extract content from result
            response_content = self._handle_team_response(result)
            
            # Handle the response based on its type
            if hasattr(response_content, 'status') and hasattr(response_content, 'insights'):
                # It's already an AmbientInsightsResponse object
                logger.info(f"Successfully generated {len(response_content.insights) if response_content.insights else 0} insights via team routing for user {user_id}")
                return response_content
            elif isinstance(response_content, str):
                try:
                    parsed_response = AmbientInsightsResponse.parse_raw(response_content)
                    logger.info(f"Successfully generated {len(parsed_response.insights) if parsed_response.insights else 0} insights via team routing for user {user_id}")
                    return parsed_response
                except Exception as parse_error:
                    logger.error(f"Error parsing team response: {str(parse_error)}")
                    # Try to extract insights from raw text as fallback
                    return AmbientInsightsResponse(
                        status="partial_success",
                        insights=None,
                        error=f"Parsing error: {str(parse_error)}"
                    )
            else:
                logger.warning(f"Unexpected response type: {type(response_content)}")
                return AmbientInsightsResponse(
                    status="error",
                    insights=None,
                    error=f"Unexpected response format: {type(response_content)}"
                )
                
        except Exception as e:
            logger.error(f"Error in InsightTeam.generate_insights: {str(e)}")
            return AmbientInsightsResponse(
                status="error",
                insights=None,
                error=f"Team coordination failed: {str(e)}"
            )
    
    def get_team_info(self) -> Dict[str, Any]:
        """
        Get information about the team configuration.
        
        Returns:
            Dict[str, Any]: Team configuration details
        """
        return {
            "team_name": self.team.name,
            "team_mode": self.team.mode,
            "agent_count": len(self.team.members),
            "agent_names": [agent.name for agent in self.team.members],
            "routing_enabled": True,
            "agentic_context": self.team.enable_agentic_context,
            "shared_interactions": self.team.share_member_interactions
        }


# Backward compatibility function
async def generate_insights_with_team(user_data: Dict[str, Any], user_id: str) -> AmbientInsightsResponse:
    """
    Generate insights using the team approach.
    Provides backward compatibility with existing code.
    """
    team_instance = InsightTeam()
    return await team_instance.generate_insights(user_data, user_id)