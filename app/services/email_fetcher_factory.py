"""
Email Fetcher Factory - Creates email fetcher agents with Gmail tools.

PATTERN: Centralized Abstraction (Pattern 5)
PURPOSE: Single source of truth for email fetcher agent creation
"""
import logging
from typing import Optional, List, Any
from app.agents.agent_config import AgentConfig
from app.gmail_toolkit.get_gmail_tools import get_gmail_tools_for_user

logger = logging.getLogger(__name__)


async def create_email_fetcher_agent(
    user_id: str,
    tools: Optional[List[Any]] = None
) -> AgentConfig:
    """
    Create email fetcher agent configuration with Gmail tools.
    
    PATTERN: Pattern 5 (Centralized Abstraction)
    
    Args:
        user_id: User ID for tool initialization
        tools: Optional pre-initialized tools list (if None, initializes Gmail tools)
    
    Returns:
        AgentConfig for email fetcher agent
    """
    # Initialize Gmail tools if not provided (Pattern 6: Toolkit Usage)
    if tools is None:
        gmail_tools = await get_gmail_tools_for_user(user_id)
        if gmail_tools:
            tools = [gmail_tools]
            logger.info(f"[EmailFetcherFactory] ✅ Initialized Gmail tools for user {user_id}")
        else:
            logger.warning(f"[EmailFetcherFactory] ⚠️ No Gmail tokens found for user {user_id}")
            tools = []
    
    # Create agent config with tools attached
    agent_config = AgentConfig(
        agent_type="email_fetcher",
        provider="google",  # Use Google Gemini for email fetching
        model_id="gemini-2.0-flash-exp",  # Fast model for tool calls
        tools=tools,
        tool_choice="auto" if tools else "none"  # Enable tool calling if tools available
    )
    
    logger.info(
        f"[EmailFetcherFactory] Created email fetcher agent config - "
        f"tools: {len(tools)} ({'GmailTools' if tools else 'None'})"
    )
    
    return agent_config

