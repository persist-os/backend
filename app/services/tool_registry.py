"""
Tool Registry - Centralized tool definitions and metadata.

●intention|goal:tool_registry_ssot|principle:configuration_over_inline|status:critical

●primary_directive|rule:centralized_definition
⊕enforcement|scope:all_tool_properties|examples:name,description,capabilities,artifact_types,init_function
⊕requirement|changes:single_file_only|never:inline_definitions
⊕goal|simplicity:one_line_tool_metadata|ssot:this_file_only

**TRUE SSOT - ONE file to configure all tools. No translation layers.**

This registry provides a single source of truth for:
- Tool metadata (name, description, capabilities)
- Artifact type mappings (which tools generate which artifacts)
- Initialization functions (how to create tool instances)
- Authentication requirements

Pattern: PT:5 (Centralized Abstraction), L:VI (Innovation Principle), PT:50 (Toolkit Tool Metadata Injection)
"""

import logging
from typing import Dict, Optional, List, Any
from app.models.tool_registry import ToolMetadata
from app.models.tool_selection import ToolSelectionOutput
from app.agents.agent_factory import run_agent
from app.utils.structured_output import get_structured_output

logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    Centralized registry for all tools.
    
    Singleton pattern - global instance initialized at startup.
    """
    
    def __init__(self):
        """Initialize empty registry."""
        self._tools: Dict[str, ToolMetadata] = {}
    
    def register_tool(self, metadata: ToolMetadata) -> None:
        """
        Register a tool with its metadata.
        
        Args:
            metadata: ToolMetadata instance with tool information
        """
        if metadata.name in self._tools:
            logger.warning(f"Tool {metadata.name} already registered, overwriting")
        
        self._tools[metadata.name] = metadata
        logger.info(f"Registered tool: {metadata.name}")
    
    def get_tool_metadata(self, tool_name: str) -> Optional[ToolMetadata]:
        """
        Get metadata for a tool.
        
        Args:
            tool_name: Tool identifier
            
        Returns:
            ToolMetadata if found, None otherwise
        """
        return self._tools.get(tool_name)
    
    def list_available_tools(self) -> List[str]:
        """
        List all registered tool names.
        
        Returns:
            List of tool names
        """
        return list(self._tools.keys())
    
    def get_all_tools(self) -> Dict[str, ToolMetadata]:
        """
        Get all registered tools.
        
        Returns:
            Dictionary mapping tool names to ToolMetadata
        """
        return self._tools.copy()
    
    def get_artifact_types_for_tool(self, tool_name: str) -> List[str]:
        """
        Get artifact types that a tool can generate/process.
        
        Pattern: L:VI (centralized mapping), explicit tool-artifact relationship
        
        Args:
            tool_name: Tool identifier (e.g., "GmailTools")
            
        Returns:
            List of artifact type names (e.g., ["email"])
        """
        tool_metadata = self.get_tool_metadata(tool_name)
        if not tool_metadata:
            logger.warning(f"Tool '{tool_name}' not found in registry")
            return []
        
        return tool_metadata.artifact_types or []
    
    async def select_tools_for_request(
        self,
        user_request: str,
        user_id: str
    ) -> ToolSelectionOutput:
        """
        Intelligently select tools for a user request using LLM.
        
        Pattern: PT:42 (Intelligent Tool Selection), L:X (Structured Output)
        
        Args:
            user_request: The user's request text
            user_id: User ID for context
            
        Returns:
            ToolSelectionOutput with selected tools, confidence, and rationale
        """
        # Build list of available tools with descriptions
        available_tools = []
        for tool_name, metadata in self._tools.items():
            tool_info = f"- {tool_name}: {metadata.description}"
            if metadata.capabilities:
                tool_info += f" (capabilities: {', '.join(metadata.capabilities)})"
            if metadata.artifact_types:
                tool_info += f" (generates: {', '.join(metadata.artifact_types)})"
            available_tools.append(tool_info)
        
        tools_list = "\n".join(available_tools) if available_tools else "No tools available"
        
        # Build selection prompt
        selection_prompt = f"""Analyze the user request and select appropriate tools from the available tools list.

USER REQUEST:
{user_request}

AVAILABLE TOOLS:
{tools_list}

INSTRUCTIONS:
1. Analyze the user request to determine what tools (if any) are needed
2. Select tools that match the user's intent (e.g., email-related requests need GmailTools)
3. Only select tools that are clearly relevant to the request
4. If no tools are needed, return an empty list
5. Provide a confidence score (0.0 to 1.0) based on how certain you are about the selection
6. Explain your reasoning in the rationale field

Return your selection as structured output with:
- selected_tools: List of tool names (e.g., ["GmailTools"] or [])
- confidence: Confidence score from 0.0 to 1.0
- rationale: Brief explanation of why these tools were selected
"""
        
        try:
            # Use LLM to select tools via structured output
            result = await run_agent(
                user_id=user_id,
                input=selection_prompt,
                agent_type="intent_analyzer",  # Use intent analyzer for tool selection
                output_schema=ToolSelectionOutput,
                stream=False
            )
            
            # Extract structured output
            selection_output = get_structured_output(
                result,
                ToolSelectionOutput,
                fallback=ToolSelectionOutput(selected_tools=[], confidence=0.0, rationale="Failed to parse tool selection")
            )
            
            if selection_output:
                # Validate selected tools exist in registry
                valid_tools = []
                for tool_name in selection_output.selected_tools:
                    if tool_name in self._tools:
                        valid_tools.append(tool_name)
                    else:
                        logger.warning(f"Selected tool {tool_name} not found in registry, skipping")
                
                # Update with validated tools
                selection_output.selected_tools = valid_tools
                
                logger.info(
                    f"Tool selection completed: {len(valid_tools)} tools selected "
                    f"(confidence: {selection_output.confidence:.2f})"
                )
                
                return selection_output
            else:
                logger.warning("Failed to extract tool selection output, returning empty selection")
                return ToolSelectionOutput(selected_tools=[], confidence=0.0, rationale="Failed to parse tool selection")
                
        except Exception as e:
            logger.error(f"Error during tool selection: {e}", exc_info=True)
            return ToolSelectionOutput(
                selected_tools=[],
                confidence=0.0,
                rationale=f"Error during tool selection: {str(e)}"
            )


# Global singleton instance
_tool_registry_instance: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """
    Get global tool registry instance (singleton).
    
    Returns:
        ToolRegistry instance
    """
    global _tool_registry_instance
    if _tool_registry_instance is None:
        _tool_registry_instance = ToolRegistry()
    return _tool_registry_instance


# Convenience functions (matching agent_registry pattern)
def get_tool_metadata(tool_name: str) -> Optional[ToolMetadata]:
    """
    Get tool metadata from registry.
    
    Args:
        tool_name: Tool identifier
        
    Returns:
        ToolMetadata if found, None otherwise
    """
    registry = get_tool_registry()
    return registry.get_tool_metadata(tool_name)


def list_available_tools() -> List[str]:
    """
    List all available tool names.
    
    Returns:
        List of tool names
    """
    registry = get_tool_registry()
    return registry.list_available_tools()


async def select_tools_for_request(user_request: str, user_id: str) -> ToolSelectionOutput:
    """
    Intelligently select tools for a user request.
    
    Convenience function that uses the global tool registry.
    
    Args:
        user_request: The user's request text
        user_id: User ID for context
        
    Returns:
        ToolSelectionOutput with selected tools, confidence, and rationale
    """
    registry = get_tool_registry()
    return await registry.select_tools_for_request(user_request, user_id)


def get_artifact_types_for_tool(tool_name: str) -> List[str]:
    """
    Get artifact types that a tool can generate/process.
    
    Convenience function that uses the global tool registry.
    
    Args:
        tool_name: Tool identifier (e.g., "GmailTools")
        
    Returns:
        List of artifact type names (e.g., ["email"])
    """
    registry = get_tool_registry()
    return registry.get_artifact_types_for_tool(tool_name)


# ==============================================================================
# TOOL INITIALIZATION WRAPPERS
# ==============================================================================

async def _initialize_gmail_tools(user_id: str) -> Any:
    """
    Initialize GmailTools for a user.
    
    This function is called by ToolInitializationService (Phase 4).
    It follows the init_function pattern: takes user_id, returns initialized tool.
    
    Pattern: PT:50 (Toolkit Tool Metadata Injection)
    
    Args:
        user_id: User ID for authentication
        
    Returns:
        Initialized GmailTools instance with function descriptions injected
        
    Raises:
        ValueError: If credentials cannot be obtained or tool cannot be initialized
    """
    # ✅ PHASE 4: Proper initialization with user context injection
    from app.gmail_toolkit.credentials import get_gmail_credentials
    
    try:
        # Get credentials for user
        credentials = await get_gmail_credentials(user_id)
        
        # Import GmailTools from agno library
        from agno.tools.gmail import GmailTools
        
        # Initialize GmailTools with credentials
        gmail_tools = GmailTools(creds=credentials)
        
        # ✅ PT:50: Inject function descriptions after initialization
        # GmailTools Toolkit doesn't automatically extract docstrings into Function descriptions
        # We must manually patch the functions dictionary to add descriptions
        if hasattr(gmail_tools, 'functions') and gmail_tools.functions:
            # Function descriptions for all 11 GmailTools functions
            function_descriptions = {
                'get_latest_emails': 'Get the latest emails from the inbox. Returns a list of email dictionaries with fields: from, subject, date, body, snippet.',
                'get_unread_emails': 'Get all unread emails from the inbox. Returns a list of unread email dictionaries with fields: from, subject, date, body, snippet.',
                'search_emails': 'Search emails using Gmail search query syntax. Returns matching emails as a list of dictionaries with fields: from, subject, date, body, snippet.',
                'get_emails_by_date': 'Get emails within a specific date range. Returns a list of email dictionaries filtered by date.',
                'get_emails_by_thread': 'Get all emails in a specific thread by thread ID. Returns a list of email dictionaries in the thread.',
                'get_emails_from_user': 'Get emails from a specific sender. Returns a list of email dictionaries from the specified user.',
                'get_emails_by_context': 'Get emails by context or conversation. Returns a list of related email dictionaries.',
                'get_starred_emails': 'Get all starred emails from the inbox. Returns a list of starred email dictionaries.',
                'send_email': 'Send a new email. Takes recipient, subject, and body parameters. Returns success status.',
                'send_email_reply': 'Reply to an existing email. Takes thread ID, subject, and body parameters. Returns success status.',
                'create_draft_email': 'Create a draft email without sending. Takes recipient, subject, and body parameters. Returns draft ID.',
            }
            
            # Patch each function's description if it exists and is None
            for func_name, func_obj in gmail_tools.functions.items():
                if func_name in function_descriptions:
                    if hasattr(func_obj, 'description') and func_obj.description is None:
                        func_obj.description = function_descriptions[func_name]
                        logger.debug(f"Injected description for {func_name}")
                    elif not hasattr(func_obj, 'description'):
                        # If Function object doesn't have description attribute, try to set it
                        try:
                            setattr(func_obj, 'description', function_descriptions[func_name])
                            logger.debug(f"Set description attribute for {func_name}")
                        except Exception as e:
                            logger.warning(f"Could not set description for {func_name}: {e}")
            
            # Verify all functions have descriptions
            missing_descriptions = []
            for func_name in function_descriptions.keys():
                if func_name in gmail_tools.functions:
                    func_obj = gmail_tools.functions[func_name]
                    if hasattr(func_obj, 'description') and func_obj.description is None:
                        missing_descriptions.append(func_name)
            
            if missing_descriptions:
                logger.warning(f"⚠️ Functions still missing descriptions after injection: {missing_descriptions}")
            else:
                logger.info(f"✅ Successfully injected descriptions for all {len(function_descriptions)} GmailTools functions")
        else:
            logger.warning("⚠️ GmailTools instance does not have 'functions' attribute - cannot inject descriptions")
        
        return gmail_tools
    except ImportError:
        # Fallback if GmailTools not available
        logger.warning("GmailTools not available from agno.tools.gmail, using placeholder")
        raise ValueError("GmailTools initialization not yet implemented (Phase 4)")
    except Exception as e:
        logger.error(f"Failed to initialize GmailTools for user {user_id}: {e}")
        raise ValueError(f"Cannot initialize GmailTools: {e}")


# ==============================================================================
# TOOL REGISTRATION
# ==============================================================================

def register_all_tools():
    """
    Register all tools in the registry.
    
    This function should be called at application startup.
    """
    registry = get_tool_registry()
    
    # Register GmailTools
    gmail_metadata = ToolMetadata(
        name="GmailTools",
        description="Gmail API tools for reading, sending, and searching emails",
        capabilities=["read_emails", "send_emails", "search_emails"],
        artifact_types=["email"],
        init_function=_initialize_gmail_tools,
        requires_auth=True,
        auth_type="oauth2"
    )
    
    registry.register_tool(gmail_metadata)
    logger.info("All tools registered successfully")

