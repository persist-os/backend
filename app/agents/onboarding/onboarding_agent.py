""" Onboarding Agent, conversational agent that helps new users through a natural, engaging onboarding experience """

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.util_functions import load_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client
import logging

# Load prompts
prompts = load_prompts(type="onboarding")
instructions = prompts["instructions"]
description = prompts["description"]

client = get_gemini_flash_client()

logger = logging.getLogger(__name__)

onboarding_agent = Agent(
    name="Onboarding Agent",
    model=Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    description=description,
    instructions=instructions,
    add_datetime_to_instructions=True,
    debug_mode=True
)
