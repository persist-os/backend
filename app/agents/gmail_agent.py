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

from pydantic import BaseModel
from typing import List, Optional

gmail_toolkit = GmailToolkit()

# --- Response Model ---
class EmailSummary(BaseModel):
    subject: str
    sender: str
    snippet: str
    date: Optional[str]
    importance: Optional[str]
    suggested_action: Optional[str]

class InboxAnalysis(BaseModel):
    total_messages: int
    important_senders: List[str]
    urgent_emails: List[EmailSummary]
    newsletters: List[EmailSummary]
    other_emails: List[EmailSummary]
    suggested_responses: List[str]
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
    credentials = get_credentials()
    client = genai.Client(
        vertexai=True,
        project=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        credentials=credentials
    )
    agent = Agent(
        name="Gmail Agent",
        model=Gemini(
            id="gemini-2.0-flash-exp",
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
def main():
    prompts = load_gmail_prompts()
    agent = create_gmail_agent(prompts)
    test_user_id = "test_user_id"  # Replace with a real user_id for actual use
    print(f"\nAnalyzing Gmail inbox for user: {test_user_id}")
    # Fetch emails using toolkit (simulate for now)
    emails = gmail_toolkit.fetch_emails(user_id=test_user_id, max_results=20)
    try:
        agent.run(
            f"Analyze these emails and provide a summary and suggested actions: {emails}",
            stream=True,
        )
    except Exception as e:
        print(f"Error analyzing inbox: {str(e)}")

if __name__ == "__main__":
    main() 