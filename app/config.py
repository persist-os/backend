import os
from dotenv import load_dotenv

def set_up():
    """Loads environment variables from .env and returns them."""
    load_dotenv()

    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
    OPENAI_API_BASE = os.getenv("OPENAI_API_BASE")

    # print("🔑 Loaded GROQ_API_KEY:", GROQ_API_KEY)
    # print("🔗 Loaded CONVEX_HTTP_URL:", CONVEX_HTTP_URL)
    # print("🔑 Loaded OPENAI_API_KEY:", OPENAI_API_KEY)
    # print("🔑 Loaded DEEPSEEK_API_KEY:", DEEPSEEK_API_KEY)
    # print("🔑 Loaded OPENAI_API_BASE:", OPENAI_API_BASE)

    if not GROQ_API_KEY or not CONVEX_HTTP_URL:
        raise ValueError("❌ Missing required environment variables!")

    return GROQ_API_KEY, CONVEX_HTTP_URL, OPENAI_API_KEY, DEEPSEEK_API_KEY, OPENAI_API_BASE

# Load and verify environment variables at import
GROQ_API_KEY, CONVEX_HTTP_URL, OPENAI_API_KEY, DEEPSEEK_API_KEY, OPENAI_API_BASE = set_up()
