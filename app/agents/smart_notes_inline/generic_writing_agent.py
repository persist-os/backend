"""
Generic Writing Agent for Smart Notes Inline.

Handles "Ask AI Anything" functionality - continues writing, expands ideas,
and generates raw content within the note-taking workflow.
"""
from app.agents.agent_factory import run_agent
from typing import Dict, Any


async def generate_writing_content(
    user_id: str,
    prompt: str,
    user_info: str = None,
    notepad_context: Dict[str, Any] = None
) -> str:
    """
    Generate raw writing content using the smart notes inline agent.
    
    This agent generates content that appears as if the user wrote it themselves,
    without any conversational framing or structured response formatting.
    
    Args:
        user_id: User identifier for agent context
        prompt: The writing prompt or continuation request
        user_info: Optional user information for context
        notepad_context: Optional notepad context for richer generation
        
    Returns:
        str: The generated writing content
    """
    result = await run_agent(
        user_id=user_id,
        input=prompt,
        agent_type="smart_notes_inline",
        provider="azure",
        model_id="gpt-4.1-mini",
        user_info=user_info,
        notepad_context=notepad_context
    )
    
    return result.run_output.content if result.run_output else "" 