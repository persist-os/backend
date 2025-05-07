import os
from google import genai
from app.utility.google_credentials import get_credentials
from functools import lru_cache
from dotenv import load_dotenv

# Load python .env
load_dotenv()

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

def summarize_with_gemini_flash(text: str, max_tokens: int = 512) -> str:
    """
    Summarize a long message using Gemini 1.5 Flash.
    Uses the production-ready cached Gemini client.
    Raises RuntimeError if the client is unavailable or the API call fails.
    """
    client = get_gemini_flash_client()
    model = "gemini-1.5-flash"
    prompt = f"Summarize the following message for a conversation transcript. Preserve key details, but be concise.\n\n{text}"
    try:
        response = client.generate(
            model=model,
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=0.3
        )
        return response.text.strip() if hasattr(response, 'text') else str(response)
    except Exception as e:
        raise RuntimeError(f"Gemini summarization failed: {e}")
