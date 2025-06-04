"""
Smart Note Agent configuration module.

Sets up the Smart Note analysis agent using the Gemini model. Loads prompts, initializes the Gemini client, and configures the agent with appropriate settings and response model.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.smart_note import SmartNotesResponse
from app.utility.util_functions import load_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client

# Placeholder response models (use SmartNotesResponse for all for now)
BrainstormResponse = SmartNotesResponse
SummaryResponse = SmartNotesResponse
ActionResponse = SmartNotesResponse

# Load prompts (placeholder, not important for now)
prompts = load_prompts(type="smart_note_gemini")
client = get_gemini_flash_client()

# Define placeholder agents for different note types
brainstorm_agent = Agent(
    name="Brainstorm Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=BrainstormResponse,
    parse_response=True,
    description="Handles brainstorm notes.",
    instructions="Analyze brainstorm notes.",
    add_datetime_to_instructions=True,
    debug_mode=True
)

summary_agent = Agent(
    name="Summary Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=SummaryResponse,
    parse_response=True,
    description="Handles summary notes.",
    instructions="Analyze summary notes.",
    add_datetime_to_instructions=True,
    debug_mode=True
)

action_agent = Agent(
    name="Action Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=ActionResponse,
    parse_response=True,
    description="Handles action notes.",
    instructions="Analyze action notes.",
    add_datetime_to_instructions=True,
    debug_mode=True
)
