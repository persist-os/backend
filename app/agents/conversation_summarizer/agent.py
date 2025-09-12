"""
Conversation Summarization Agent for real-time chat analysis.

This agent analyzes individual chat messages and conversation segments
to extract key insights and maintain running summaries for fingerprint evolution.
"""

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import json


class ConversationInsight(BaseModel):
    """Represents a key insight extracted from conversation."""
    insight_type: str = Field(..., description="Type of insight: goal, preference, constraint, pattern, etc.")
    content: str = Field(..., description="The actual insight content")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence level in this insight")
    context: str = Field(..., description="Context where this insight was found")
    importance: str = Field(..., description="Importance level: low, medium, high, critical")


class ConversationSummary(BaseModel):
    """Summary of conversation segment with key insights."""
    segment_id: str = Field(..., description="Unique identifier for this conversation segment")
    message_count: int = Field(..., description="Number of messages in this segment")
    key_insights: List[ConversationInsight] = Field(..., description="Key insights extracted")
    working_style_hints: List[str] = Field(..., description="Hints about working style")
    goal_clarity: str = Field(..., description="How clear the project goals are: unclear, emerging, clear, very_clear")
    collaboration_preferences: List[str] = Field(..., description="Collaboration style preferences detected")
    time_preferences: List[str] = Field(..., description="Time and scheduling preferences detected")
    complexity_indicators: List[str] = Field(..., description="Indicators of project complexity")
    emotional_tone: str = Field(..., description="Overall emotional tone: excited, uncertain, focused, overwhelmed, etc.")
    next_questions: List[str] = Field(..., description="Suggested follow-up questions")
    summary: str = Field(..., description="Brief summary of this conversation segment")


def create_conversation_summarizer_agent() -> Agent:
    """Create and configure the Conversation Summarizer Agent."""
    
    # Load prompts for the agent
    prompts = load_prompts(type="conversation_summarizer")
    
    # Initialize Gemini client
    client = get_gemini_flash_client()
    
    return Agent(
        name="Conversation Summarizer Agent",
        model=Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        description=prompts["description"],
        instructions=prompts["instructions"],
        output_schema=ConversationSummary,
        parse_response=True,
        add_datetime_to_context=True,
        debug_mode=False
    )


# Create the agent instance
conversation_summarizer_agent = create_conversation_summarizer_agent()
