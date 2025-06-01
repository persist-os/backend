from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.util_functions import load_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client
from pydantic import BaseModel, Field
from typing import List, Optional

# Define the response model for the ideas agent
class IdeaItem(BaseModel):
    content: str = Field(description="The full text of the content idea")
    summary: Optional[str] = Field(None, description="A short summary of the idea")
    actionable_steps: Optional[List[str]] = Field(None, description="Specific actionable steps to implement the idea")

class SmartNoteIdeasResponse(BaseModel):
    ideas: List[IdeaItem] = Field(description="List of content ideas generated based on user notes and context")

# Load prompts
prompts = load_prompts(type="smart_notes_ideas")
instructions = prompts["instructions"]
description = prompts["description"]

client = get_gemini_flash_client()

idea_agent = Agent(
    name="Smart Note Ideas Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=SmartNoteIdeasResponse, 
    parse_response=True,
    description=description,
    instructions=instructions,
    add_datetime_to_instructions=True,
    debug_mode=True
)
