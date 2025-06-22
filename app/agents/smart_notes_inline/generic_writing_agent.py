"""
Generic Writing Agent for Smart Notes Inline.

Handles "Ask AI Anything" functionality - continues writing, expands ideas,
and answers arbitrary prompts within the note-taking workflow.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt
from pydantic import BaseModel, Field

class GenericWritingResponse(BaseModel):
    """Response model for generic writing continuation."""
    continuation: str = Field(..., description="The content continuation to append to the note")

# Initialize Gemini client
client = get_gemini_flash_client()

generic_writing_agent = Agent(
    name="Generic Writing Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client,
    ),
    response_model=GenericWritingResponse,
    parse_response=True,
    markdown=True,
    description=load_prompt("smart_notes_inline/description"),
    instructions=load_prompt("smart_notes_inline/instructions"),
    add_datetime_to_instructions=True,
    debug_mode=True
) 