"""
Tool Initialization Service - Centralized tool initialization with user-specific credentials.

Centralized service for initializing toolkits with user-specific credentials.
Pattern: Mirrors agent_factory.py - centralized, declarative, extensible.
Handles both stateless tools (google_search) and user-specific tools (gmail, calendar).

Usage:
    toolkit = await ToolInitializationService.initialize_toolkit(
        tool_name="gmail",
        user_id="user123",
        context={"project_id": "proj_123"}
    )
"""
from typing import Optional, Dict, Any
from agno.tools import Toolkit
from agno.tools.googlesearch import GoogleSearchTools
from agno.tools.gmail import GmailTools
import logging

logger = logging.getLogger(__name__)


class ToolInitializationService:
    """
    Centralized service for initializing toolkits with user-specific credentials.
    
    Pattern: Mirrors agent_factory.py - centralized, declarative, extensible.
    Handles both stateless tools (google_search) and user-specific tools (gmail, calendar).
    """
    
    @staticmethod
    async def initialize_toolkit(
        tool_name: str,
        user_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Optional[Toolkit]:
        """
        Initialize a toolkit instance with user-specific credentials if needed.
        
        Args:
            tool_name: Name of tool (google_search, gmail, calendar)
            user_id: User ID for user-specific tools (required for gmail, calendar)
            context: Additional context (project_id, widget_config, etc.)
        
        Returns:
            Toolkit instance or None if initialization fails
        """
        if tool_name == "google_search":
            # Stateless tool - no user_id needed
            return GoogleSearchTools(
                enable_google_search=True,
                fixed_max_results=5,
                fixed_language="en",
                timeout=10
            )
        
        elif tool_name == "gmail":
            # User-specific tool - requires user_id
            if not user_id:
                logger.warning(
                    "[ToolInitializationService] Gmail tools require user_id - skipping"
                )
                return None
            
            try:
                # Use proven pattern from test_gmail_tools_isolated.py:140-168
                # Pattern 2: Backend-to-Convex Bridge (use toolkit functions)
                from app.gmail_toolkit.token_handler import get_validated_gmail_tokens
                from app.gmail_toolkit.credentials import create_credentials_from_tokens
                
                # Fetch tokens from Convex
                tokens, error = await get_validated_gmail_tokens(user_id)
                
                if not tokens or error:
                    logger.warning(
                        f"[ToolInitializationService] Failed to fetch Gmail tokens for user {user_id}: {error}"
                    )
                    return None
                
                # Create Credentials object from tokens
                credentials = create_credentials_from_tokens(tokens)
                
                # Initialize GmailTools with credentials (no file needed)
                # According to Agno docs: GmailTools(creds=Credentials) accepts pre-fetched credentials
                # NOTE: Don't pass scopes explicitly - GmailTools will use scopes from the credentials object
                gmail_tools = GmailTools(creds=credentials)
                
                logger.info(
                    f"[ToolInitializationService] ✅ Initialized GmailTools for user {user_id}"
                )
                return gmail_tools
                
            except Exception as e:
                logger.error(
                    f"[ToolInitializationService] Error initializing Gmail tools for user {user_id}: {e}",
                    exc_info=True
                )
                return None
        
        elif tool_name == "calendar":
            # TODO: Future - Calendar tools require user-specific OAuth tokens
            # Similar pattern to Gmail - needs credential management infrastructure
            logger.warning(
                "[ToolInitializationService] Calendar tools requested but not yet implemented - "
                "requires credential management infrastructure"
            )
            return None
        
        else:
            logger.warning(
                f"[ToolInitializationService] Unknown tool name: {tool_name} - skipping"
            )
            return None


# Singleton instance (Pattern 5: Centralized Abstraction)
_tool_initialization_service: Optional[ToolInitializationService] = None

def get_tool_initialization_service() -> ToolInitializationService:
    """Get singleton ToolInitializationService instance."""
    global _tool_initialization_service
    if _tool_initialization_service is None:
        _tool_initialization_service = ToolInitializationService()
    return _tool_initialization_service

