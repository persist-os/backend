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
import json
import logging

# Load prompt templates for agent description and instructions
prompts = load_prompts(type="youtube")

# Initialize Gemini client for Vertex AI
client = get_gemini_flash_client()

# Add debug logging for schema generation
logger = logging.getLogger(__name__)

# Log the generated schema for debugging
try:
    schema = YouTubeAnalysisResponse.model_json_schema()
    logger.info(f"[YouTubeAgent] Generated schema: {json.dumps(schema, indent=2)}")
    
    # Specifically check for any list fields with missing item types
    def check_schema_for_empty_items_type(obj, path=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                current_path = f"{path}.{key}" if path else key
                if key == "items" and isinstance(value, dict) and value.get("type") == "":
                    logger.error(f"[YouTubeAgent] Found empty items.type at path: {current_path}")
                elif isinstance(value, (dict, list)):
                    check_schema_for_empty_items_type(value, current_path)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                current_path = f"{path}[{i}]"
                check_schema_for_empty_items_type(item, current_path)
    
    check_schema_for_empty_items_type(schema)
    
except Exception as e:
    logger.error(f"[YouTubeAgent] Error generating or validating schema: {e}")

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
