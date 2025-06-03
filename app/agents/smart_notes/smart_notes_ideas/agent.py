from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.utility.util_functions import load_prompts
from app.agents.gemini_flash_utils import get_gemini_flash_client
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import json
import logging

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

# Log the generated schema for debugging
try:
    schema = SmartNoteIdeasResponse.model_json_schema()
    logger.info(f"[SmartNoteIdeasAgent] Generated schema: {json.dumps(schema, indent=2)}")
    
    # Specifically check for any list fields with missing item types
    def check_schema_for_empty_items_type(obj, path=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                current_path = f"{path}.{key}" if path else key
                if key == "items" and isinstance(value, dict) and value.get("type") == "":
                    logger.error(f"[SmartNoteIdeasAgent] Found empty items.type at path: {current_path}")
                elif isinstance(value, (dict, list)):
                    check_schema_for_empty_items_type(value, current_path)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                current_path = f"{path}[{i}]"
                check_schema_for_empty_items_type(item, current_path)
    
    check_schema_for_empty_items_type(schema)
    
except Exception as e:
    logger.error(f"[SmartNoteIdeasAgent] Error generating or validating schema: {e}")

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
