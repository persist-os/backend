""" Gmail agent for analyzing and managing Gmail messages using AI workflows.

This agent provides AI-driven insights and actions for Gmail, such as summarizing inbox, prioritizing emails, and suggesting responses.
"""

import os
from google import genai
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from agno.agent import Agent
from agno.models.google import Gemini
from app.gmail_toolkit.core import GmailToolkit
from app.utility import load_prompt
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.convex_toolkit import ConvexToolkit

from pydantic import BaseModel
from typing import List, Optional

gmail_toolkit = GmailToolkit()

# --- Response Model ---
class EmailSummary(BaseModel):
    sender: str
    subject: str
    snippet: str
    date: str
    urgency: Optional[str] = None  # "high", "medium", "low", or null
    category: str  # e.g., "brand_deal", "collaboration", "media_opportunity"
    priority: str  # "high", "medium", "low"
    sender_credibility: str  # "verified", "established", "unknown"

class InboxAnalysis(BaseModel):
    total_messages: int
    important_senders: List[str]
    important_emails: List[EmailSummary]
    urgent_actions: List[str]  # Time-sensitive items requiring immediate attention
    suggested_responses: List[str]
    persona_matches: List[str]  # Opportunities that align with creator's specific niches
    summary: str

# --- Prompt Loader ---
def load_gmail_prompts():
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"gmail/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/gmail/")
            raise
    return prompts

# --- Agent Factory ---
def create_gmail_agent(prompts):
    """
    Create a Gmail agent with the given prompts.
    """
    client = get_gemini_flash_client()
    agent = Agent(
        name="Gmail Agent",
        model=Gemini(
            id="gemini-2.0-flash",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=InboxAnalysis,
        parse_response=True,
        debug_mode=True
    )
    return agent

# --- Example Main ---
async def main():
    prompts = load_gmail_prompts()
    agent = create_gmail_agent(prompts)
    convex_toolkit = ConvexToolkit()
    email = os.getenv("GMAIL_USER_EMAIL")  # Or prompt the user for an email
    if not email:
        print("Please set the GMAIL_USER_EMAIL environment variable.")
        return
    # Get user info from Convex
    user_info_str = convex_toolkit.get_user_by_email(email)
    print(f"Raw user_info_str: {user_info_str}")  # Debug print for raw response
    import json
    try:
        user_info = json.loads(user_info_str)
        if user_info.get("success") and user_info.get("data") and "user_id" in user_info["data"]:
            user_id = user_info["data"]["user_id"]
        else:
            print(f"Could not find user_id for email {email}: {user_info}")
            return
    except Exception as e:
        print(f"Error parsing user info: {e}\nRaw response: {user_info_str}")
        return

    print(f"\nAnalyzing Gmail inbox for user: {user_id}")
    emails = await gmail_toolkit.get_emails(user_id=user_id, max_results=20)
    try:
        agent.run(
            f"Analyze these emails and provide a summary and suggested actions: {emails}",
            stream=True,
        )
    except Exception as e:
        print(f"Error analyzing inbox: {str(e)}")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main()) 