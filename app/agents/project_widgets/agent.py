"""
Project Widgets Agent for generating personalized project widgets.

This agent takes a completed project fingerprint and generates customized widgets
that provide value for the specific project type, working style, and user preferences.
"""

from agno.agent import Agent
from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.models.project_widgets import ProjectWidgetsConfig


def create_project_widgets_agent() -> Agent:
    """Create and configure the Project Widgets Agent using Azure provider."""
    
    # Configure agent to use Azure
    config = AgentConfig(
        agent_type="project_widgets",
        provider=ModelProvider.AZURE
    )
    
    return create_agent(
        user_id="system",
        agent_config=config,
        response_model=ProjectWidgetsConfig
    )


# Create the agent instance
project_widgets_agent = create_project_widgets_agent()
