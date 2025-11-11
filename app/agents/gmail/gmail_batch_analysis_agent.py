"""
Gmail Batch Analysis Agent (AI-powered, business-focused)

This agent analyzes Gmail threads using AI to extract the same actionable, business-focused values as the hardcoded approach in gmail_batch_analysis.py. The output structure and logic must match the hardcoded version, but all value extraction and insight generation is performed by the LLM using business context and email content.
"""

import logging
from typing import List, Dict, Any
from app.utility.util_functions import load_prompt
from pydantic import BaseModel, Field
from app.agents.gemini_flash_utils import get_gemini_flash_client
from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION

logger = logging.getLogger(__name__)

class GmailBatchInsight(BaseModel):
    platform: str = Field("gmail", description="Always 'gmail'")
    title: str = Field(..., description="Business-focused title of the insight")
    impact: str = Field(..., description="Impact statement with explicit or qualitative value")
    whyNow: List[str] = Field(..., description="Why this is important now")
    actionSteps: List[str] = Field(..., description="Actionable next steps")
    expectedOutcome: str = Field(..., description="Expected outcome from taking action")
    threadSummary: str = Field(..., description="Brief 2-3 sentence summary of the thread")
    sourceDetails: List[str] = Field(..., description="Key details about the email (sender, subject, date, etc.)")
    relatedItems: List[Dict[str, str]] = Field(..., description="Supporting data points (sender, value, urgency, stage, etc.)")
    threadDetails: List[Dict[str, str]] = Field(..., description="Thread metadata: threadId, subject, snippet, date, from")
    confidence: int = Field(..., description="Confidence score 0-100")
    timing: str = Field(..., description="Timing urgency: immediate, this_week, this_month, ongoing")


def create_gmail_batch_agent(prompts: Dict[str, str], context: Dict[str, Any]):
    client = get_gemini_flash_client()
    model = Gemini(
        id="gemini-2.0-flash",
        vertexai=True,
        project_id=GOOGLE_PROJECT_ID,
        location=GOOGLE_LOCATION,
        client=client
    )
    return Agent(
        name="Gmail Batch Analysis Agent",
        model=model,
        instructions=(
            prompts['instructions'] +
            "\n\nFor each email thread provided, generate a separate GmailBatchInsight object (unless the thread is truly irrelevant). Your output MUST be a JSON array of insights, with one insight per relevant email thread. If no threads are relevant, return a single fallback insight as described above."
        ),
        description=prompts['description'],
        context=context,
        response_model=list,  # Use plain list for a flat array of insights
        parse_response=True,
        debug_mode=True
    ) 