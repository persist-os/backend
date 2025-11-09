import os
import logging
from functools import lru_cache
from dotenv import load_dotenv
from agno.agent import Agent
from agno.models.groq import Groq

logger = logging.getLogger(__name__)

# Load python .env
load_dotenv()

@lru_cache(maxsize=1)
def get_groq_client():
    """
    Returns a singleton Groq client instance, cached for the process lifetime.
    Uses environment variables for configuration. Thread-safe for FastAPI/gunicorn.
    Raises RuntimeError if configuration is missing.
    
    Sample usage:
    
    from app.agents.groq_utils import get_groq_client
    model = get_groq_client()
    agent = Agent(
        model=model,
        instructions="Summarize the following text concisely while preserving key information and context.",
        add_datetime_to_context=False,
        debug_mode=False
    )
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY must be set in environment variables.")
    
    try:
        return Groq(
            id="openai/gpt-oss-20b",
            api_key=api_key
        )
    except Exception as e:
        raise RuntimeError(f"Failed to instantiate Groq client: {e}")

def summarize_with_groq(text: str) -> str:
    """
    Summarizes text using Groq's openai/gpt-oss-20b model.
    
    Args:
        text: The text to summarize
        
    Returns:
        str: The summarized text
    """
    if not text or len(text.strip()) == 0:
        return ""
    
    try:
        model = get_groq_client()
        agent = Agent(
            model=model,
            instructions="Summarize the following text concisely while preserving key information and context.",
            add_datetime_to_context=False,
            debug_mode=False
        )
        
        result = agent.run(f"Please summarize this text:\n\n{text}")
        return result.get_content_as_string() if result else text
        
    except Exception as e:
        logger.error(f"Error summarizing with Groq: {e}", exc_info=True)
        # Fallback: return original text if summarization fails
        return text
