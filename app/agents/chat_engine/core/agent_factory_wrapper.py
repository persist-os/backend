"""
Agent factory wrapper for chat processing.

Handles agent creation with standard chat configuration.
"""

from typing import Optional, Dict, Any
from app.agents.agent_factory import create_agent, AgentConfig, AIModelConfig


def create_chat_agent(
    user_id: str,
    session_id: Optional[str],
    user_info: str,
    notepad_context: Optional[Dict[str, Any]] = None
):
    """
    Create chat agent with standard configuration.
    
    Args:
        user_id: User identifier
        session_id: Optional session identifier
        user_info: User context information
        notepad_context: Optional notepad context
        
    Returns:
        Configured chat agent
    """
    # Create agent with context using GPT-4.1-Nano
    agent_config = AgentConfig(
        agent_type="chat",
        debug_mode=False,
        add_datetime_to_context=True,
        model_settings=AIModelConfig(
            temperature=0.7,  # Default temperature for balanced responses
            max_tokens=2048,  # Reasonable default for chat
            top_p=0.95,  # Default top_p value
            frequency_penalty=0.0,  # Default frequency penalty
            presence_penalty=0.0  # Default presence penalty
        )
    )
    
    agent = create_agent(
        user_id=user_id,
        session_id=session_id,
        user_info=user_info,
        agent_config=agent_config,
        notepad_context=notepad_context
    )
    
    return agent
