"""
Tool Mapper - Maps granular tool names to tool instances.

Maps tool names (e.g., "send_email", "search_web") from prompt blocks to actual
tool instances (e.g., GmailTools) for agent execution.

Pattern: Centralized abstraction (Pattern 5 from patterns.md)
"""

import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


# Tool Registry: Maps granular tool names to tool initialization functions
# Each function returns a tool instance when called with user_id
TOOL_REGISTRY: Dict[str, Any] = {}


async def get_tool_instance(tool_name: str, user_id: str) -> Optional[Any]:
    """
    Get tool instance for given tool name and user.
    
    Args:
        tool_name: Granular tool name (e.g., "send_email", "search_web")
        user_id: User ID for tool initialization (credentials, etc.)
    
    Returns:
        Tool instance (e.g., GmailTools) or None if tool not found/failed
    """
    if not tool_name or not isinstance(tool_name, str):
        logger.warning(f"[ToolMapper] Invalid tool_name: {tool_name}")
        return None
    
    if tool_name not in TOOL_REGISTRY:
        logger.warning(
            f"[ToolMapper] Tool '{tool_name}' not found in registry. "
            f"Available tools: {list(TOOL_REGISTRY.keys())}"
        )
        return None
    
    try:
        tool_initializer = TOOL_REGISTRY[tool_name]
        tool_instance = await tool_initializer(user_id)
        
        if tool_instance:
            # Log available methods for debugging
            tool_methods = []
            if hasattr(tool_instance, 'functions'):
                tool_methods = list(tool_instance.functions.keys())
            elif hasattr(tool_instance, 'tools'):
                tool_methods = [getattr(t, '__name__', str(t)) for t in tool_instance.tools]
            
            logger.info(
                f"[ToolMapper] ✅✅✅ TOOL INITIALIZED: '{tool_name}' for user {user_id}"
            )
            if tool_methods:
                logger.info(
                    f"[ToolMapper] 🔧 Tool '{tool_name}' provides {len(tool_methods)} methods: "
                    f"{', '.join(tool_methods[:5])}{'...' if len(tool_methods) > 5 else ''}"
                )
        else:
            logger.warning(f"[ToolMapper] Tool '{tool_name}' initializer returned None for user {user_id}")
        
        return tool_instance
    except Exception as e:
        logger.error(
            f"[ToolMapper] Failed to initialize tool '{tool_name}' for user {user_id}: {e}",
            exc_info=True
        )
        return None


async def _init_gmail_tools(user_id: str) -> Optional[Any]:
    """
    Initialize GmailTools for user.
    
    Pattern: Follows test_gmail_tools_isolated.py:140-168
    - Fetch tokens from Convex
    - Create credentials from tokens
    - Initialize GmailTools with credentials
    """
    try:
        from agno.tools.gmail import GmailTools
        from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
        from app.gmail_toolkit.credentials import create_credentials_from_tokens
        
        # Fetch tokens from Convex
        tokens, error = await get_validated_gmail_tokens(user_id)
        
        if not tokens or error:
            logger.warning(
                f"[ToolMapper] Failed to fetch Gmail tokens for user {user_id}: {error}"
            )
            return None
        
        # Create credentials from tokens
        credentials = create_credentials_from_tokens(tokens)
        
        # Initialize GmailTools with credentials
        gmail_tools = GmailTools(creds=credentials)
        
        return gmail_tools
        
    except Exception as e:
        logger.error(f"[ToolMapper] Gmail tools initialization error: {e}", exc_info=True)
        return None


# Register tools
# All Gmail-related tools map to the same GmailTools instance (contains all methods)

# Email Reading Tools
TOOL_REGISTRY["read_email"] = _init_gmail_tools  # Generic read (backward compatibility)
TOOL_REGISTRY["get_latest_emails"] = _init_gmail_tools  # Get latest emails
TOOL_REGISTRY["get_unread_emails"] = _init_gmail_tools  # Get unread emails
TOOL_REGISTRY["search_emails"] = _init_gmail_tools  # Search emails by query
TOOL_REGISTRY["get_emails_by_thread"] = _init_gmail_tools  # Get emails from thread
TOOL_REGISTRY["get_emails_by_date"] = _init_gmail_tools  # Get emails by date range
TOOL_REGISTRY["get_emails_from_user"] = _init_gmail_tools  # Get emails from specific user
TOOL_REGISTRY["get_starred_emails"] = _init_gmail_tools  # Get starred emails
TOOL_REGISTRY["get_emails_by_context"] = _init_gmail_tools  # Get emails by context/search term

# Email Sending Tools
TOOL_REGISTRY["send_email"] = _init_gmail_tools  # Send email immediately
TOOL_REGISTRY["send_email_reply"] = _init_gmail_tools  # Reply to email thread
TOOL_REGISTRY["create_draft_email"] = _init_gmail_tools  # Create draft email

# TODO: Add more tools as needed (search_web, search_wikipedia, calculate, etc.)

