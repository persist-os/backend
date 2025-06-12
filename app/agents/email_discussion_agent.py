""" Email Discussion Agent for analyzing and discussing the full content of a single email or thread. """

import os
from google import genai
from app.utility.google_credentials import get_credentials
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from agno.agent import Agent
from agno.models.google import Gemini
from app.utility import load_prompt
from app.agents.gemini_flash_utils import get_gemini_flash_client

from pydantic import BaseModel
from typing import List, Optional, Dict, Any

# --- Response Model ---
class EmailDiscussionSummary(BaseModel):
    summary: str
    action_items: Optional[List[str]]
    tone: Optional[str]
    urgency: Optional[str]
    answers: Optional[Dict[str, Any]]

# --- Prompt Loader ---
def load_email_discussion_prompts():
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(f"email_discussion/{prompt_name}")
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in /app/prompts/email_discussion/")
            raise
    return prompts

# --- Agent Factory ---
def create_email_discussion_agent(prompts):
    client = get_gemini_flash_client()
    agent = Agent(
        name="Email Discussion Agent",
        model=Gemini(
            id="gemini-2.0-flash-exp",
            vertexai=True,
            project_id=GOOGLE_PROJECT_ID,
            location=GOOGLE_LOCATION,
            client=client
        ),
        instructions=prompts['instructions'],
        description=prompts['description'],
        response_model=EmailDiscussionSummary,
        parse_response=True,
        debug_mode=True
    )
    return agent

# --- Example Main ---
def main():
    prompts = load_email_discussion_prompts()
    agent = create_email_discussion_agent(prompts)
    # Example: load a test email from env or file
    email_body = os.getenv("TEST_EMAIL_BODY", "This is a test email about a partnership opportunity. Please review and respond.")
    email_subject = os.getenv("TEST_EMAIL_SUBJECT", "Partnership Opportunity")
    email_from = os.getenv("TEST_EMAIL_FROM", "partner@example.com")
    email_data = {
        "subject": email_subject,
        "from": email_from,
        "body": email_body
    }
    print(f"\nAnalyzing email:\nSubject: {email_subject}\nFrom: {email_from}\nBody: {email_body}\n")
    try:
        result = agent.run(
            f"Analyze and discuss this email:\nSubject: {email_subject}\nFrom: {email_from}\nBody: {email_body}",
            stream=True,
        )
        print("\nResult:", result)
    except Exception as e:
        print(f"Error analyzing email: {str(e)}")

if __name__ == "__main__":
    main() 