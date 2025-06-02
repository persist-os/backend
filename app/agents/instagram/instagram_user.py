import json
import string
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.models.instagram_models import UserDataAnalysis as UserAnalysis
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.agents.instagram.utils import load_instagram_prompts

# Load prompt templates for agent description and instructions
comments_prompts, user_prompts, media_prompts, post_prompts, activity_prompts = load_instagram_prompts()

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Create and configure the Instagram user analysis agent
instagram_user_agent = Agent(
    name="Instagram User Analysis Agent",
    model=Gemini(
        id="gemini-2.0-flash-exp",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    response_model=UserAnalysis,
    description=user_prompts["description"],
    instructions=user_prompts["instructions"],
    add_datetime_to_instructions=True,
    debug_mode=False,
    parse_response=True
)
