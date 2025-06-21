"""
Analytics Insight Agent for Smart Notes.

Specializes in analyzing notes of type "analytics_insight" - data analysis,
performance metrics, insights from analytics tools, and data-driven observations.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt

# Initialize Gemini client
client = get_gemini_flash_client()

analytics_insight_agent = Agent(
    name="Analytics Insight Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    markdown=True,
    description=load_prompt("smart_notes_typed/analytics_insight/description"),
    instructions=load_prompt("smart_notes_typed/analytics_insight/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
) 