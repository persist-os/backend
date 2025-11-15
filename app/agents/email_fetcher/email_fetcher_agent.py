"""
Email Fetcher Agent - Dedicated agent for fetching emails via Gmail tools.

PATTERN: Pattern 12 (Context Enrichment via ContextProfile)
PURPOSE: Single responsibility - fetch emails based on user request before any other widgets
"""
import logging
from typing import Dict, Any, Optional, List
from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile

logger = logging.getLogger(__name__)


async def fetch_emails_for_user(
    user_id: str,
    user_message: str,
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None,
    tools: Optional[List[Any]] = None
) -> Dict[str, Any]:
    """
    Fetch emails using Gmail tools based on user request.
    
    PATTERN: Pattern 12 (Context Enrichment via ContextProfile)
    Uses run_agent() with tools attached to execute email fetching.
    
    Args:
        user_id: User ID for authentication
        user_message: User's message containing email request (e.g., "latest email", "last 5 emails")
        conversation_id: Optional conversation ID for context
        project_id: Optional project ID for context
        tools: Optional pre-initialized Gmail tools (if None, factory initializes them)
    
    Returns:
        Dict with:
            - success: bool
            - emails: List of email dicts (if successful)
            - error: Optional error message
            - tool_calls_made: List of tool calls executed
    """
    try:
        logger.info(
            f"[EmailFetcherAgent] Fetching emails for user {user_id} - "
            f"message: {user_message[:100]}..."
        )
        
        # Initialize Gmail tools if not provided (Pattern 5: Centralized Abstraction)
        if tools is None:
            from app.gmail_toolkit.get_gmail_tools import get_gmail_tools_for_user
            gmail_tools = await get_gmail_tools_for_user(user_id)
            if gmail_tools:
                tools = [gmail_tools]
                logger.info(f"[EmailFetcherAgent] ✅ Initialized Gmail tools for user {user_id}")
            else:
                logger.warning(f"[EmailFetcherAgent] ⚠️ No Gmail tokens found for user {user_id}")
                return {
                    "success": False,
                    "emails": [],
                    "error": "No Gmail credentials found. Please connect your Gmail account first.",
                    "tool_calls_made": []
                }
        
        if not tools:
            logger.warning(f"[EmailFetcherAgent] No Gmail tools available for user {user_id}")
            return {
                "success": False,
                "emails": [],
                "error": "No Gmail credentials found. Please connect your Gmail account first.",
                "tool_calls_made": []
            }
        
        # Build prompt that instructs agent to fetch emails based on user request
        # Extract intent from user message
        user_message_lower = user_message.lower()
        fetch_prompt = _build_fetch_prompt(user_message, user_message_lower)
        
        # Execute email fetcher agent via run_agent() (Pattern 12: Context Enrichment)
        result = await run_agent(
            user_id=user_id,
            input=fetch_prompt,
            agent_type="email_fetcher",
            provider="google",  # Use Google Gemini for email fetching
            model_id="gemini-2.0-flash-exp",  # Fast model for tool calls
            session_id=conversation_id,
            project_id=project_id,
            tools=tools,  # Pass Gmail tools
            context_profile=ContextProfile(
                include_user_info=True,
                include_shards=False,  # No need for shards for email fetching
                include_project_items=False,  # No need for project items
                include_a2a_notes=False,  # No need for A2A notes
                manual_overrides={
                    "project_id": project_id,
                    "conversation_id": conversation_id
                } if project_id and conversation_id else {}
            )
        )
        
        # Extract tool calls made
        tool_calls_made = []
        if hasattr(result, 'run_output') and hasattr(result.run_output, 'messages'):
            for msg in result.run_output.messages:
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    tool_calls_made.extend(
                        msg.tool_calls if isinstance(msg.tool_calls, list) else [msg.tool_calls]
                    )
                elif hasattr(msg, 'role') and msg.role == 'tool':
                    # Tool result message - count as tool call made
                    tool_calls_made.append({"type": "tool_result", "role": "tool"})
        
        # Extract email data from tool results
        emails = _extract_emails_from_result(result)
        
        if emails:
            logger.info(
                f"[EmailFetcherAgent] ✅ Successfully fetched {len(emails)} email(s) - "
                f"tool calls: {len(tool_calls_made)}"
            )
            return {
                "success": True,
                "emails": emails,
                "tool_calls_made": tool_calls_made,
                "error": None
            }
        else:
            logger.warning(
                f"[EmailFetcherAgent] ⚠️ No emails extracted from agent result - "
                f"tool calls: {len(tool_calls_made)}"
            )
            return {
                "success": False,
                "emails": [],
                "tool_calls_made": tool_calls_made,
                "error": "No emails found or tool calls failed"
            }
        
    except Exception as e:
        logger.error(f"[EmailFetcherAgent] Failed to fetch emails: {e}", exc_info=True)
        return {
            "success": False,
            "emails": [],
            "error": str(e),
            "tool_calls_made": []
        }


def _build_fetch_prompt(user_message: str, user_message_lower: str) -> str:
    """
    Build prompt that instructs agent to fetch emails based on user request.
    
    Args:
        user_message: Original user message
        user_message_lower: Lowercased user message for pattern matching
    
    Returns:
        Prompt string for email fetcher agent
    """
    # Detect fetch intent from user message
    if any(phrase in user_message_lower for phrase in ["latest email", "most recent email", "last email", "newest email"]):
        return f"""Fetch the latest email from Gmail.

User request: "{user_message}"

**INSTRUCTIONS:**
1. Call get_latest_emails(count=1) to fetch the most recent email
2. Return the email data (sender, subject, body, date) as structured JSON
3. Include all relevant email metadata (thread ID, message ID, etc.)

**REQUIRED OUTPUT:**
Return the email data in JSON format with fields: sender, subject, body, date, messageId, threadId"""
    
    elif any(phrase in user_message_lower for phrase in ["last 5", "last 5 emails", "5 emails", "recent 5"]):
        return f"""Fetch the last 5 emails from Gmail.

User request: "{user_message}"

**INSTRUCTIONS:**
1. Call get_latest_emails(count=5) to fetch the 5 most recent emails
2. Return the email data as a list of email objects
3. Include all relevant email metadata for each email

**REQUIRED OUTPUT:**
Return a JSON array of email objects with fields: sender, subject, body, date, messageId, threadId"""
    
    elif "search" in user_message_lower or "find" in user_message_lower:
        # Extract search query from user message
        # Simple extraction - look for text after "search for", "find", etc.
        search_query = _extract_search_query(user_message)
        return f"""Search emails in Gmail.

User request: "{user_message}"

**INSTRUCTIONS:**
1. Call search_emails(query="{search_query}", count=10) to search emails
2. Return matching emails as a list
3. Include all relevant email metadata

**REQUIRED OUTPUT:**
Return a JSON array of matching email objects with fields: sender, subject, body, date, messageId, threadId"""
    
    else:
        # Default: fetch latest email
        return f"""Fetch emails from Gmail based on the user's request.

User request: "{user_message}"

**INSTRUCTIONS:**
1. Determine the appropriate Gmail tool to use based on the user's request
2. Call the tool (get_latest_emails, search_emails, or get_emails_by_date as appropriate)
3. Return the email data in structured JSON format

**AVAILABLE TOOLS:**
- get_latest_emails(count=N) - Get the N most recent emails
- search_emails(query="...", count=10) - Search emails by query
- get_emails_by_date(start_date=..., num_emails=10) - Get emails in date range

**REQUIRED OUTPUT:**
Return email data as JSON with fields: sender, subject, body, date, messageId, threadId"""


def _extract_search_query(user_message: str) -> str:
    """Extract search query from user message."""
    # Simple extraction - look for text after "search for", "find emails about", etc.
    user_message_lower = user_message.lower()
    
    search_patterns = [
        "search for",
        "find emails about",
        "search emails for",
        "find",
        "emails about",
        "messages about"
    ]
    
    for pattern in search_patterns:
        if pattern in user_message_lower:
            # Extract text after pattern
            idx = user_message_lower.find(pattern)
            query_start = idx + len(pattern)
            query_text = user_message[query_start:].strip()
            # Remove common suffixes
            for suffix in [".", "!", "?", "please", "thanks"]:
                if query_text.lower().endswith(suffix):
                    query_text = query_text[:-len(suffix)].strip()
            if query_text:
                return query_text
    
    # Fallback: use entire message as query
    return user_message.strip()


def _extract_emails_from_result(result) -> List[Dict[str, Any]]:
    """
    Extract email data from agent execution result.
    
    Args:
        result: AgentInvocationResult from run_agent()
    
    Returns:
        List of email dicts
    """
    emails = []
    
    try:
        # Check for tool results in messages
        if hasattr(result, 'run_output') and hasattr(result.run_output, 'messages'):
            for msg in result.run_output.messages:
                if hasattr(msg, 'role') and msg.role == 'tool':
                    # Tool result - extract email data
                    if hasattr(msg, 'content'):
                        content = msg.content
                        # Try to parse as JSON
                        import json
                        try:
                            if isinstance(content, str):
                                # Try to extract JSON from string
                                if "{" in content or "[" in content:
                                    # Look for JSON-like structures
                                    # Simple extraction - look for list/dict patterns
                                    # This is a basic parser - may need enhancement
                                    emails_data = json.loads(content) if content.strip().startswith(('{', '[')) else None
                                    if emails_data:
                                        if isinstance(emails_data, list):
                                            emails.extend(emails_data)
                                        elif isinstance(emails_data, dict):
                                            emails.append(emails_data)
                        except (json.JSONDecodeError, ValueError):
                            # Not JSON - try to extract from text
                            logger.debug(f"[EmailFetcherAgent] Tool result not JSON: {content[:100]}")
        
        # Also check run_output.content for email data
        if not emails and hasattr(result, 'run_output') and hasattr(result.run_output, 'content'):
            content = result.run_output.content
            if isinstance(content, str):
                import json
                try:
                    # Try to parse as JSON
                    emails_data = json.loads(content) if content.strip().startswith(('{', '[')) else None
                    if emails_data:
                        if isinstance(emails_data, list):
                            emails.extend(emails_data)
                        elif isinstance(emails_data, dict):
                            emails.append(emails_data)
                except (json.JSONDecodeError, ValueError):
                    logger.debug(f"[EmailFetcherAgent] Content not JSON: {content[:100]}")
        
    except Exception as e:
        logger.error(f"[EmailFetcherAgent] Failed to extract emails from result: {e}", exc_info=True)
    
    return emails

