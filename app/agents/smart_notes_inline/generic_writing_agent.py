"""
Generic Writing Agent for Smart Notes Inline.

Handles "Ask AI Anything" functionality - continues writing, expands ideas,
and generates raw content within the note-taking workflow.
"""
from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from typing import Dict, Any

def create_generic_writing_agent(user_id: str, user_info: str = None, notepad_context: Dict[str, Any] = None):
    """
    Create a generic writing agent that outputs raw content without structured parsing.
    
    This agent generates content that appears as if the user wrote it themselves,
    without any conversational framing or structured response formatting.
    """
    agent_config = AgentConfig(
        agent_type="smart_notes_inline",
        provider=ModelProvider.AZURE,
        debug_mode=False,
        add_dependencies_to_context=True,
        add_datetime_to_context=True,
        required_prompts=["system", "description", "instructions"]  # Include system prompt for first-person rules
    )
    
    return create_agent(
        user_id=user_id,
        agent_config=agent_config,
        user_info=user_info,
        notepad_context=notepad_context,
        response_model=None,  # No structured output - raw content only
        parse_response=False  # Don't parse response - return raw string
    ) 