"""
Idea Bank Agent for Smart Notes.

Specializes in analyzing notes of type "idea_bank" - creative concepts, brainstorming content,
potential opportunities, and innovative thinking patterns.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt

# Initialize Gemini client
client = get_gemini_flash_client()

idea_bank_agent = Agent(
    name="Idea Bank Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    markdown=True,
    description=load_prompt("smart_notes_typed/idea_bank/description"),
    instructions=load_prompt("smart_notes_typed/idea_bank/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
) 