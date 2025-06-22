"""
Reflection Journal Agent for Smart Notes.

Specializes in analyzing notes of type "reflection_journal" - personal reflections,
learning insights, retrospectives, and introspective content.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt

# Initialize Gemini client
client = get_gemini_flash_client()

reflection_journal_agent = Agent(
    name="Reflection Journal Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    markdown=True,
    description=load_prompt("smart_notes_typed/reflection_journal/description"),
    instructions=load_prompt("smart_notes_typed/reflection_journal/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
) 