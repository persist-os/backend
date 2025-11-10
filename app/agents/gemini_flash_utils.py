import os
from google import genai
from app.utility.google_credentials import get_credentials
from functools import lru_cache
from dotenv import load_dotenv
import logging

# Load python .env
load_dotenv()

logger = logging.getLogger(__name__)

project = os.getenv("GOOGLE_PROJECT_ID")
location = os.getenv("GOOGLE_LOCATION")

@lru_cache(maxsize=1)
def get_gemini_flash_client():
    """
    Returns a singleton Gemini client instance, cached for the process lifetime.
    Uses environment variables for configuration. Thread-safe for FastAPI/gunicorn.
    Raises RuntimeError if configuration is missing.
    """
    if not project or not location:
        raise RuntimeError("GOOGLE_PROJECT_ID and GOOGLE_LOCATION must be set in environment variables.")
    credentials = get_credentials()
    try:
        return genai.Client(
            vertexai=True,
            project=project,
            location=location,
            credentials=credentials
        )
    except Exception as e:
        raise RuntimeError(f"Failed to instantiate Gemini client: {e}")

def summarize_with_gemini_flash(text: str) -> str:
    """
    Summarize a long message using Gemini 2.0 Flash with Agno Agent pattern.
    Uses the production-ready cached Gemini client.
    Uses agent_factory to ensure add_datetime_to_context=True by default.
    Returns the original text if summarization fails.
    """
    # Lazy import to avoid circular dependency with agent_factory
    from app.agents.agent_factory import create_agent
    
    prompt = f"Summarize the following message for a conversation transcript. Preserve key details, but be concise.\n\n{text}"
    
    try:
        # Use agent_factory - add_datetime_to_context=True is enforced automatically
        agent = create_agent(
            user_id="system",
            agent_type="summarization",
            provider="google",
            model_id="gemini-2.0-flash"
        )
        
        response = agent.run(
            input=prompt,
            stream=False,
            add_to_memory=False
        )
        return response.get_content_as_string() if response else text
    except Exception as e:
        logger.error(f"Error summarizing text: {str(e)}")
        return text
