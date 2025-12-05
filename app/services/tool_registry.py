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
        user_id: str,
        conversation_summary: Optional[str] = None
    ) -> ToolSelectionOutput:
        """
        Intelligently select tools for a user request using LLM.
        
        Pattern: PT:42 (Intelligent Tool Selection), PT:12 (Context Enrichment), L:X (Structured Output)
        
        Args:
            user_request: The user's request text
            user_id: User ID for context
            conversation_summary: Optional conversation summary or recent messages for context-aware tool selection
            
        Returns:
            ToolSelectionOutput with selected tools, confidence, and rationale
        """
        # Build list of available tools with enhanced descriptions
        available_tools = []
        for tool_name, metadata in self._tools.items():
            # Start with detailed description if available, otherwise use basic description
            tool_info = f"- {tool_name}: {metadata.detailed_description or metadata.description}"
            
            # Add use cases if available
            if metadata.use_cases:
                tool_info += f"\n  Use Cases: {', '.join(metadata.use_cases)}"
            
            # Add user intent keywords if available
            if metadata.user_intent_keywords:
                tool_info += f"\n  User Intent Indicators: {', '.join(metadata.user_intent_keywords)}"
            
            # Add example requests if available
            if metadata.example_requests:
                tool_info += f"\n  Example Requests: {', '.join(metadata.example_requests[:3])}"  # Limit to 3 examples
            
            # Add capabilities and artifact types
            if metadata.capabilities:
                tool_info += f"\n  Capabilities: {', '.join(metadata.capabilities)}"
            if metadata.artifact_types:
                tool_info += f"\n  Generates: {', '.join(metadata.artifact_types)}"
            
            available_tools.append(tool_info)
        
        tools_list = "\n".join(available_tools) if available_tools else "No tools available"
        
        # Build conversation context section if available
        conversation_context_section = ""
        if conversation_summary:
            conversation_context_section = f"""
CONVERSATION CONTEXT:
{conversation_summary}

"""
        
        # Build selection prompt
        selection_prompt = f"""Analyze the user request and select appropriate tools from the available tools list.
{conversation_context_section}USER REQUEST:
{user_request}

AVAILABLE TOOLS:
{tools_list}

INSTRUCTIONS:
1. **Read the detailed descriptions carefully** - Each tool includes use cases, user intent keywords, and example requests
2. **Match user intent to tool capabilities** - Look for keywords, phrases, or scenarios that match the tool's use cases
3. **Consider implicit needs** - Users may not explicitly mention tools, but their request may require tool capabilities:
   - Location/place requests → GoogleMapsTools
   - Email-related requests → GmailTools
   - Website/web content requests → Crawl4AITools
4. **Check example requests** - If the user's request is similar to any tool's example requests, that tool is likely needed
5. **Consider tools mentioned in previous messages** - If conversation context is provided, check if tools were already mentioned or selected in earlier messages to avoid redundant analysis
6. **Only select tools that are clearly relevant** - Don't select tools if the user's request doesn't match any use cases
7. **Provide confidence score** (0.0 to 1.0) based on:
   - How well the request matches use cases and keywords (high confidence)
   - How similar the request is to example requests (high confidence)
   - Whether the tool is necessary for completing the task (high confidence)
   - If the request is vague or doesn't clearly need a tool (low confidence)
8. **Explain your reasoning** in the rationale field, referencing specific use cases, keywords, or examples that matched

Return your selection as structured output with:
- selected_tools: List of tool names (e.g., ["GoogleMapsTools"] or [])
- confidence: Confidence score from 0.0 to 1.0
- rationale: Brief explanation referencing which use cases, keywords, or examples matched the user's request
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


async def select_tools_for_request(
    user_request: str, 
    user_id: str, 
    conversation_summary: Optional[str] = None
) -> ToolSelectionOutput:
    """
    Intelligently select tools for a user request.
    
    Convenience function that uses the global tool registry.
    
    Args:
        user_request: The user's request text
        user_id: User ID for context
        conversation_summary: Optional conversation summary or recent messages for context-aware tool selection
        
    Returns:
        ToolSelectionOutput with selected tools, confidence, and rationale
    """
    registry = get_tool_registry()
    return await registry.select_tools_for_request(user_request, user_id, conversation_summary)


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

async def _initialize_google_maps_tools(user_id: str) -> Any:
    """
    Initialize GoogleMapTools for a user.
    
    This function is called by ToolInitializationService (Phase 5).
    It follows the init_function pattern: takes user_id, returns initialized tool.
    
    Pattern: PT:5 (Centralized Abstraction), PT:50 (Toolkit Tool Metadata Injection)
    
    Args:
        user_id: User ID (not used for Google Maps, but required for pattern consistency)
        
    Returns:
        Initialized GoogleMapTools instance
        
    Raises:
        ValueError: If API key cannot be obtained or tool cannot be initialized
    """
    import os
    
    try:
        # Get API key from environment
        api_key = os.getenv("GOOGLE_MAPS_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_MAPS_API_KEY environment variable not set")
        
        # Import GoogleMapTools from agno library (note: singular "Map", not "Maps")
        try:
            from agno.tools.google_maps import GoogleMapTools
        except ImportError:
            # Fallback: Try alternative import path
            try:
                from agno.tools import GoogleMapTools
            except ImportError:
                logger.warning("GoogleMapTools not available from agno.tools, using placeholder")
                raise ValueError("GoogleMapTools initialization not yet implemented (Phase 5)")
        
        # Initialize GoogleMapTools with API key (parameter is 'key', not 'api_key')
        google_maps_tools = GoogleMapTools(key=api_key)
        
        logger.info(f"✅ Successfully initialized GoogleMapTools")
        return google_maps_tools
    except Exception as e:
        logger.error(f"Failed to initialize GoogleMapTools: {e}")
        raise ValueError(f"Cannot initialize GoogleMapTools: {e}")


async def _initialize_crawl4ai_tools(user_id: str) -> Any:
    """
    Initialize Crawl4AITools for a user.
    
    This function is called by ToolInitializationService (Phase 5).
    It follows the init_function pattern: takes user_id, returns initialized tool.
    
    Pattern: PT:5 (Centralized Abstraction), PT:50 (Toolkit Tool Metadata Injection)
    
    Args:
        user_id: User ID (not used for Crawl4AI, but required for pattern consistency)
        
    Returns:
        Initialized Crawl4AITools instance
        
    Raises:
        ValueError: If tool cannot be initialized
    """
    try:
        # Import Crawl4aiTools from agno library (note: lowercase 'ai' in class name)
        try:
            from agno.tools.crawl4ai import Crawl4aiTools
        except ImportError:
            # Fallback: Try alternative import path
            try:
                from agno.tools import Crawl4aiTools
            except ImportError:
                logger.warning("Crawl4aiTools not available from agno.tools, using placeholder")
                raise ValueError("Crawl4aiTools initialization not yet implemented (Phase 5)")
        
        # Initialize Crawl4aiTools with default config
        # Crawl4AI doesn't require API keys - uses default configuration
        crawl4ai_tools = Crawl4aiTools()
        
        logger.info(f"✅ Successfully initialized Crawl4aiTools")
        return crawl4ai_tools
    except Exception as e:
        logger.error(f"Failed to initialize Crawl4aiTools: {e}")
        raise ValueError(f"Cannot initialize Crawl4aiTools: {e}")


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
        detailed_description=(
            "Access and manage Gmail accounts to read, send, search, and organize emails. "
            "This tool connects to the user's Gmail account (requires OAuth2 authentication) and can "
            "retrieve real email data, compose and send emails, search through email history, and extract "
            "information from email threads. Use this when users need to work with their actual email data, "
            "send emails on their behalf, or analyze their email communications."
        ),
        capabilities=["read_emails", "send_emails", "search_emails", "get_email_threads", "compose_emails"],
        artifact_types=["email"],
        use_cases=[
            "User wants to send an email or draft an email",
            "User needs to find specific emails or search email history",
            "User wants to analyze their email communications or inbox",
            "User mentions checking emails, reading messages, or email content",
            "User needs to follow up on emails or respond to messages",
            "User wants to extract information from their email account"
        ],
        user_intent_keywords=[
            "send email", "compose email", "draft email", "email someone", "reach out via email",
            "check my emails", "read my emails", "find email", "search emails", "email from",
            "reply to email", "respond to", "follow up email", "email thread", "inbox",
            "my gmail", "my emails", "email account", "email history", "recent emails"
        ],
        example_requests=[
            "Send an email to john@example.com about the project update",
            "Find all emails from last week about the meeting",
            "Check my inbox for any urgent messages",
            "Draft an email to follow up on the proposal",
            "What emails did I receive about the conference?",
            "Search for emails containing 'invoice' from the last month"
        ],
        init_function=_initialize_gmail_tools,
        requires_auth=True,
        auth_type="oauth2"
    )
    
    registry.register_tool(gmail_metadata)
    
    # Register GoogleMapsTools (Phase 5)
    google_maps_metadata = ToolMetadata(
        name="GoogleMapsTools",
        description="Google Maps API tools for location search, directions, geocoding",
        detailed_description=(
            "Search for places, get directions, find locations, and work with geographic data using Google Maps. "
            "This tool can find businesses, restaurants, services, and points of interest by name or category. "
            "It can calculate routes and travel times between locations, convert addresses to coordinates (geocoding), "
            "and convert coordinates back to addresses (reverse geocoding). Use this when users mention locations, "
            "places, addresses, directions, travel, or need to find businesses or services in a specific area. "
            "Perfect for creating location-based lists, finding nearby options, or planning routes."
        ),
        capabilities=["search_places", "get_directions", "geocode_address", "reverse_geocode", "get_distance_matrix", "validate_address"],
        artifact_types=["structured_list", "report"],
        use_cases=[
            "User wants to find places, businesses, or services (e.g., 'find coffee shops', 'restaurants near me')",
            "User mentions locations, addresses, or geographic areas",
            "User needs directions or route planning between locations",
            "User wants to compare options in different locations",
            "User asks about 'nearby', 'close to', 'in [city/area]', or 'around [location]'",
            "User needs location data for a list or report (e.g., 'best restaurants in SF')",
            "User mentions travel, visiting places, or going somewhere"
        ],
        user_intent_keywords=[
            "find", "search for", "look for", "places", "restaurants", "coffee shops", "hotels", "stores",
            "near me", "nearby", "close to", "in [city]", "around [location]", "at [address]",
            "directions", "how to get to", "route", "travel time", "distance", "how far",
            "location", "address", "where is", "where to find", "best [places] in [city]",
            "top [places]", "recommended [places]", "list of [places] in [area]"
        ],
        example_requests=[
            "Find coffee shops in San Francisco",
            "What are the best restaurants near downtown?",
            "I need directions from the airport to downtown",
            "Find hotels close to the convention center",
            "Search for gyms in my area",
            "What are the top-rated restaurants in New York?",
            "Find all the coffee shops near 123 Main St",
            "I'm looking for places to visit in Paris"
        ],
        init_function=_initialize_google_maps_tools,
        requires_auth=False,  # API key from environment
        auth_type="api_key"
    )
    registry.register_tool(google_maps_metadata)
    
    # Register Crawl4AITools (Phase 5)
    crawl4ai_metadata = ToolMetadata(
        name="Crawl4AITools",
        description="Web crawling and scraping tools for extracting content from websites",
        detailed_description=(
            "Extract and analyze content from websites by crawling web pages and scraping information. "
            "This tool can visit URLs, extract text, images, links, and structured data from web pages, "
            "follow links to crawl entire websites, and extract specific information from HTML. "
            "Use this when users mention websites, URLs, web pages, online content, or need to gather "
            "information from the internet. Perfect for research, data collection, competitive analysis, "
            "or extracting information from multiple web sources."
        ),
        capabilities=["web_crawler", "extract_content", "scrape_website", "extract_text", "follow_links"],
        artifact_types=["report", "structured_list"],
        use_cases=[
            "User mentions a website, URL, or web page they want information from",
            "User wants to extract data or content from online sources",
            "User needs to research information from multiple websites",
            "User mentions 'scrape', 'crawl', 'extract from website', or 'get data from URL'",
            "User wants to analyze or compare information from different websites",
            "User needs to gather information from the internet or online sources"
        ],
        user_intent_keywords=[
            "website", "url", "web page", "scrape", "crawl", "extract from", "get data from",
            "information from", "content from", "read from", "analyze website", "check website",
            "visit website", "online", "internet", "web", "from [url]", "from [website]"
        ],
        example_requests=[
            "Extract information from https://example.com",
            "Scrape data from this website",
            "Get the content from this URL",
            "Crawl this website and extract all the product information",
            "Analyze the content from these web pages",
            "Extract text and links from this website"
        ],
        init_function=_initialize_crawl4ai_tools,
        requires_auth=False,  # No auth needed
        auth_type=None
    )
    registry.register_tool(crawl4ai_metadata)
    
    logger.info("All tools registered successfully")

