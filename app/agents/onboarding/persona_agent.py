"""
⚠️ DEPRECATED: PERSONA AGENT - SCHEDULED FOR REMOVAL

This entire persona agent system has been deprecated and replaced by the crystal system.
This agent is kept for backwards compatibility only and will be removed in a future version.

TODO: Remove this entire file after confirming no active usage
TODO: Migrate any remaining persona generation to crystal system
TODO: Update all imports to use crystal agents instead

@deprecated Use crystal system agents instead
"""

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
    add_datetime_to_context=True,
    debug_mode=False,
    output_schema=PersonaModel,
    parse_response=True
)
