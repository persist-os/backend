from fastapi import APIRouter, Depends, HTTPException, Body
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis
from pydantic import BaseModel, Field
from app.gmail_toolkit.core import GmailToolkit
import logging

router = APIRouter(prefix="/gmail", tags=["Gmail"])
logger = logging.getLogger(__name__)

class InboxAnalysisRequest(BaseModel):
    """Request model for Gmail inbox analysis."""
    user_id: str = Field(..., description="The ID of the user whose inbox to analyze.")
    max_results: int = Field(50, description="Maximum number of emails to fetch and analyze.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "max_results": 50
                }
            ]
        }
    }

@router.post("/analyze-inbox", response_model=InboxAnalysis)
async def analyze_inbox(request: InboxAnalysisRequest = Body(...)):
    """
    Analyze a user's Gmail inbox using the agentic workflow.
    """
    gmail_toolkit = GmailToolkit()
    try:
        emails = gmail_toolkit.fetch_emails(user_id=request.user_id, max_results=request.max_results)
        if not emails or (isinstance(emails, list) and 'error' in emails[0]):
            raise HTTPException(status_code=500, detail=f"Failed to fetch emails: {emails[0]['error'] if emails and 'error' in emails[0] else 'Unknown error'}")
        prompts = load_gmail_prompts()
        agent = create_gmail_agent(prompts)
        # Run the agent (synchronously for now)
        result = agent.run(
            f"Analyze these emails and provide a summary and suggested actions: {emails}",
            stream=False,
        )
        # If agent returns a RunResponse, extract content
        if hasattr(result, 'content'):
            return result.content
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gmail agent analysis failed: {str(e)}") 