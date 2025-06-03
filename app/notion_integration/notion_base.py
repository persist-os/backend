import os
from notion_client import Client
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Prefer GitHub Actions env vars if present, otherwise fallback to .env
NOTION_API_KEY = os.getenv("NOTION_TOKEN") or os.getenv("NOTION_API_KEY")
NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID = os.getenv("NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID") or os.getenv("NOTION_DATABASE_ID")
NOTION_PROMPT_FEEDBACK_DATABASE_ID = os.getenv("NOTION_PROMPT_FEEDBACK_DATABASE_ID") or os.getenv("NOTION_DATABASE_ID")
NOTION_PROMPT_LIBRARY_DATABASE_ID = os.getenv("NOTION_PROMPT_LIBRARY_DATABASE_ID") or os.getenv("NOTION_DATABASE_ID")
NOTION_AGENT_PROPOSAL_DATABASE_ID = os.getenv("NOTION_AGENT_PROPOSAL_DATABASE_ID") or os.getenv("NOTION_DATABASE_ID")

# Set up Notion client
notion = Client(auth=NOTION_API_KEY)

# Export these for use in other modules
__all__ = [
    "notion",
    "NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID",
    "NOTION_PROMPT_FEEDBACK_DATABASE_ID",
    "NOTION_PROMPT_LIBRARY_DATABASE_ID",
    "NOTION_AGENT_PROPOSAL_DATABASE_ID",
]
