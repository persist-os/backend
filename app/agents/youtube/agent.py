"""
YouTube Agent configuration module.

Sets up the YouTube analysis agent using the Gemini model. Loads prompts, initializes the Gemini client, and configures the agent with appropriate settings and response model.
"""
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.youtube_models import YouTubeAnalysisResponse
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompts

# Load prompt templates for agent description and instructions
prompts = load_prompts(type="youtube")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the YouTube agent
# - Uses Gemini model (Vertex AI)
# - Response model is YouTubeAnalysisResponse
# - Prompts and instructions loaded from prompt files
youtube_agent = Agent(
    name="YouTube Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    description=prompts["description"],
    instructions=prompts["instructions"],
    add_datetime_to_instructions=True,
    response_model=YouTubeAnalysisResponse,
    parse_response=True
)
