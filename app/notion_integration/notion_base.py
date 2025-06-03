import os
from notion_client import Client
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Notion API key from environment
NOTION_API_KEY = os.getenv("NOTION_API_KEY")

# Notion Database IDs from environment
NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID = os.getenv("NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID")
NOTION_PROMPT_FEEDBACK_DATABASE_ID = os.getenv("NOTION_PROMPT_FEEDBACK_DATABASE_ID")
NOTION_PROMPT_LIBRARY_DATABASE_ID = os.getenv("NOTION_PROMPT_LIBRARY_DATABASE_ID")

# Set up Notion client
notion = Client(auth=NOTION_API_KEY)

# Export these for use in other modules
__all__ = [
    "notion",
    "NOTION_PROMPT_EDIT_REQUEST_DATABASE_ID",
    "NOTION_PROMPT_FEEDBACK_DATABASE_ID",
    "NOTION_PROMPT_LIBRARY_DATABASE_ID",
]
