from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.util_functions import load_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import json
import logging
from app.utility.schema_utils import check_schema_for_empty_items_type

# Simplified response model that avoids nested object references in lists
class SmartNoteIdeasResponse(BaseModel):
    """Simplified response model to avoid Gemini schema issues with nested objects in lists."""
    ideas_content: List[str] = Field(default_factory=list, description="List of content ideas")
    ideas_summaries: List[str] = Field(default_factory=list, description="List of idea summaries")
    ideas_steps: List[str] = Field(default_factory=list, description="List of actionable steps for all ideas combined")

# Load prompts
prompts = load_prompts(type="smart_notes_ideas")
instructions = prompts["instructions"]
description = prompts["description"]

client = get_gemini_flash_client()

# Add debug logging for schema generation
logger = logging.getLogger(__name__)

# Only generate and log schema if debug logging is enabled
if logger.isEnabledFor(logging.DEBUG):
    try:
        schema = SmartNoteIdeasResponse.model_json_schema()
        logger.debug("[SmartNoteIdeasAgent] Generated schema: %s", json.dumps(schema, indent=2))

        # Specifically check for any list fields with missing item types
        check_schema_for_empty_items_type(schema, logger)

    except Exception as e:
        logger.error("[SmartNoteIdeasAgent] Error generating or validating schema: %s", e)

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
