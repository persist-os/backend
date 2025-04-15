import os
from dotenv import load_dotenv

def set_up():
    """Loads environment variables from .env and returns them."""
    load_dotenv()

    # AI API Keys
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

    # API Endpoints
    CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")
    OPENAI_API_BASE = os.getenv("OPENAI_API_BASE")

    # Google Cloud Configuration
    GOOGLE_PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID")
    GOOGLE_LOCATION = os.getenv("GOOGLE_LOCATION")

    # Instagram Configuration
    INSTAGRAM_CLIENT_ID = os.getenv("INSTAGRAM_CLIENT_ID")
    INSTAGRAM_CLIENT_SECRET = os.getenv("INSTAGRAM_CLIENT_SECRET")
    INSTAGRAM_REDIRECT_URI = os.getenv("INSTAGRAM_REDIRECT_URI")

    return (
        OPENAI_API_KEY,
        GEMINI_API_KEY,
        CONVEX_HTTP_URL,
        OPENAI_API_BASE,
        GOOGLE_PROJECT_ID,
        GOOGLE_LOCATION,
        INSTAGRAM_CLIENT_ID,
        INSTAGRAM_CLIENT_SECRET,
        INSTAGRAM_REDIRECT_URI
    )

# Load and verify environment variables at import
(
    OPENAI_API_KEY,
    GEMINI_API_KEY,
    CONVEX_HTTP_URL,
    OPENAI_API_BASE,
    GOOGLE_PROJECT_ID,
    GOOGLE_LOCATION,
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI
) = set_up()
