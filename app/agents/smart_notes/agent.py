"""
Smart Note Agent configuration module.

Sets up the Smart Note analysis agent using the Gemini model. Loads prompts, initializes the Gemini client, and configures the agent with appropriate settings and response model.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.smart_note import SmartNotesResponse
from app.agents.smart_notes.utils import load_smart_note_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Load prompt templates for agent description and instructions
prompts = load_prompts(type="smart_note_gemini")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Smart Note agent
# - Uses Gemini model (Vertex AI)
# - Response model is SmartNoteResponse
# - Prompts and instructions loaded from prompt files
smart_note_agent = Agent(
    name="Smart Note Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=SmartNotesResponse,
    parse_response=True,
    description=prompts["description"],
    instructions=prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=True
)
