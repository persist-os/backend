""" Persona Agent, takes in a transcript of onboarding conversation and creates a persona for the user """

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.util_functions import load_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client
import logging
from app.models.persona_models import PersonaModel

# Load prompts
prompts = load_prompts(type="persona")
instructions = prompts["instructions"]
description = prompts["description"]

client = get_gemini_flash_client()

logger = logging.getLogger(__name__)

persona_agent = Agent(
    name="Persona Agent",
    model=Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    ),
    description=description,
    instructions=instructions,
    #add_datetime_to_context=True,
    #add_datetime_to_instructions=True,
    debug_mode=True,
    #output_schema=PersonaModel,
    #response_model=PersonaModel,
    parse_response=True
)
