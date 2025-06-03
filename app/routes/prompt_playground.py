from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field
from typing import Any, Dict
from app.notion_integration.submit_feedback import submit_feedback
from app.notion_integration.submit_edit_request import submit_edit_request
from app.notion_integration.submit_agent_proposal import submit_agent_proposal
from typing import List, Optional, Union # Make sure these are imported at the top if not already
from datetime import date, datetime # Make sure these are imported at the top if not already
from app.agents.playground_agent import create_playground_agent, PlaygroundAgentResponse
import logging
import traceback
from app.prompts.prompt_parser import parse_prompts

class AgentProposalRequest(BaseModel):
    title: str = Field(..., description="Title of the agent proposal")
    justification: Optional[str] = Field(None, description="Justification for the agent")
    name: Optional[str] = Field(None, description="Name of the person submitting the proposal")
    target_users: Optional[List[str]] = Field(None, description="List of target user group names (must match Notion options)")
    use_cases: Optional[str] = Field(None, description="Use cases for the agent")
    description: Optional[str] = Field(None, description="Detailed description of the agent")
    status: Optional[str] = Field(None, description="Initial status of the proposal (e.g., 'Draft', 'In Review')")
    instructions: Optional[str] = Field(None, description="Instructions for the agent or proposal review")
    submission_date: Optional[Union[str, date, datetime]] = Field(None, description="Date of submission (ISO format string, or date/datetime object)")

class AgentProposalResponse(BaseModel):
    ok: bool
    result: Any = None
    error: str = None


router = APIRouter(prefix="/prompt-playground", tags=["Prompt Playground"])

logger = logging.getLogger("prompt_playground")
logger.setLevel(logging.INFO)

class PlaygroundAnalyzeRequest(BaseModel):
    description: str = Field(..., description="Agent description")
    instructions: str = Field(..., description="Agent instructions")
    message: str = Field(..., description="Message to send to the agent")

class PlaygroundAnalyzeResponse(BaseModel):
    output: Any

class GetPromptsResponse(BaseModel):
    prompts: Dict[str, Any]

class PlaygroundFeedbackRequest(BaseModel):
    name: str = Field(..., description="Name for the feedback entry (Notion title)")
    prompt_title: str = Field(..., description="Prompt title (must match library)")
    feedback: str = Field(..., description="Feedback text")
    model_output: str = Field(..., description="Model output text")
    rating: str = Field(..., description="Rating (e.g. '⭐⭐⭐⭐⭐ 5 - Excellent')")

class PlaygroundFeedbackResponse(BaseModel):
    ok: bool
    result: Any = None
    error: str = None

class PlaygroundEditRequest(BaseModel):
    name: str = Field(..., description="Name for the edit request entry (Notion Name property)")
    request_title: str = Field(..., description="Short summary/title for the edit request")
    prompt_title: str = Field(..., description="Prompt title (must match library)")
    justification: str = Field(..., description="Justification for the edit request")
    old_description: str = Field(..., description="Previous description")
    new_description: str = Field(..., description="New description")
    old_instructions: str = Field(..., description="Previous instructions")
    new_instructions: str = Field(..., description="New instructions")
    status: str = Field("Pending", description="Status for the edit request (default: Pending)")
    synced: bool = Field(False, description="Whether this edit has been synced (default: False)")


@router.post("/analyze", response_model=PlaygroundAnalyzeResponse)
async def analyze_prompt_playground(
    body: PlaygroundAnalyzeRequest = Body(...)
):
    """
    Run a playground agent with dynamic prompts and a message.
    """
    try:
        logger.info(f"Received playground analyze request: description={body.description[:50]}, instructions={body.instructions[:50]}, message={body.message[:50]}")
        agent = create_playground_agent(
            description=body.description,
            instructions=body.instructions
        )
        logger.info("Created playground agent. Running agent...")
        result = agent.run(body.message)
        logger.info(f"Agent run complete. Result type: {type(result)}. Result: {repr(result)[:500]}")
        if hasattr(result, 'output'):
            logger.info(f"Result has 'output' attribute. Output type: {type(result.output)}. Output: {repr(result.output)[:500]}")
        else:
            logger.info("Result does not have 'output' attribute.")
        return PlaygroundAnalyzeResponse(output=result.output if hasattr(result, 'output') else result)
    except ValueError as ve:
        logger.error(f"ValueError in playground analyze: {ve}\n{traceback.format_exc()}")
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Exception in playground analyze: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Agent error: {str(e)}")


@router.post("/submit_feedback", response_model=PlaygroundFeedbackResponse)
async def submit_playground_feedback(body: PlaygroundFeedbackRequest = Body(...)):
    """
    Submit feedback for a prompt to the Notion Prompt Feedback table.
    All fields are required. Rating must match one of the Notion options.
    """
    # Normalize prompt_title to use underscores
    normalized_prompt_title = body.prompt_title.replace(' ', '_')
    result = submit_feedback(
        prompt_title=normalized_prompt_title,
        feedback=body.feedback,
        model_output=body.model_output,
        rating=body.rating,
        name=body.name,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Unknown error"))
    return PlaygroundFeedbackResponse(ok=True, result=result["result"])

@router.post("/submit_edit_request", response_model=PlaygroundFeedbackResponse)
async def submit_playground_edit_request(body: PlaygroundEditRequest = Body(...)):
    """
    Submit an edit request for a prompt to the Notion Prompt Edit Requests table.
    All fields are required except status/synced (defaults provided).
    The edit request will include name, request_title, prompt_title, edited_by, old_description, new_description, old_instructions, new_instructions.
    """
    try:
        result = submit_edit_request(
            name=body.name,
            request_title=body.request_title,
            # Normalize prompt_title to use underscores
            prompt_title=body.prompt_title.replace(' ', '_'),
            justification=body.justification,
            old_description=body.old_description,
            new_description=body.new_description,
            old_instructions=body.old_instructions,
            new_instructions=body.new_instructions,
            status=body.status,
            synced=body.synced,
        )
        return PlaygroundFeedbackResponse(ok=True, result=result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/get_prompts", response_model=GetPromptsResponse)
async def get_prompts():
    """
    Return all available prompts in a structured format for the frontend.
    """
    try:
        prompts = parse_prompts()
        return GetPromptsResponse(prompts=prompts)
    except Exception as e:
        logger.error(f"Exception in get_prompts: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Prompt parsing error: {str(e)}")


# --- Agent Proposal Submission --- #

@router.post("/submit-agent-proposal", response_model=AgentProposalResponse)
async def handle_submit_agent_proposal(body: AgentProposalRequest = Body(...)):
    """
    Submit an agent proposal to the Notion 'Agent Proposals' database.
    """
    try:
        logger.info(f"Received agent proposal submission: title='{body.title}'")
        
        # The submit_agent_proposal function is designed to take keyword arguments
        # directly from the Pydantic model's dict representation.
        submission_payload = body.dict(exclude_none=True) # Exclude_none to handle optional fields gracefully

        notion_page = submit_agent_proposal(**submission_payload)
        
        page_id = notion_page.get("id") if isinstance(notion_page, dict) else None
        if page_id:
            logger.info(f"Agent proposal '{body.title}' submitted successfully. Page ID: {page_id}")
            return AgentProposalResponse(ok=True, result={"page_id": page_id})
        else:
            logger.error(f"Agent proposal '{body.title}' submission failed to return a page ID. Response: {notion_page}")
            raise HTTPException(status_code=500, detail="Failed to submit agent proposal: Notion API did not return expected response.")

    except HTTPException as http_exc: # Re-raise HTTPExceptions from submit_agent_proposal or validation
        logger.warning(f"HTTPException during agent proposal submission for '{body.title}': {http_exc.detail}")
        raise http_exc
    except Exception as e:
        logger.error(f"Error submitting agent proposal '{body.title}': {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to submit agent proposal: {str(e)}")