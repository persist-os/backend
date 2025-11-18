"""
Prompt Composition Helper for Agent Factory

Extracted helper functions for Universal Prompt System integration.
Keeps agent_factory.py clean and focused on core agent creation logic.

Pattern:
- Pure async functions
- Takes AgentInvocationConfig as parameter
- Returns composed prompts or None on failure
- Defensive error handling
"""

import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


async def compose_prompt_from_blocks(
    invocation_config: Any,  # AgentInvocationConfig
    agent_type: str,
    user_input: Any,
    provider: Optional[str] = None
) -> Optional[str]:
    """
    Compose prompt from Convex prompt blocks using Universal Prompt System.
    
    This enables:
    - Platform-level prompts (all widgets get)
    - Project-level prompts (all widgets in project)
    - Widget-level prompts (specific to widget family)
    - Operation-level prompts (specific operations)
    - Automatic prompt learning and improvement
    - Provider-specific sanitization (Azure jailbreak filter protection)
    - Early tool instruction injection (0-10% of prompt for maximum LLM visibility)
    
    Args:
        invocation_config: AgentInvocationConfig with project_id, widget_config, etc.
        agent_type: Agent type for fallback tag
        user_input: User's input to append to prompt
        provider: Optional provider for sanitization (azure, google, groq, aws)
        
    Returns:
        Composed prompt string or None if composition fails
    """
    try:
        from app.services.prompt_query_service import get_prompt_query_service, PromptQueryContext
        
        query_service = get_prompt_query_service()
        
        # Build query context from invocation config
        context = PromptQueryContext(
            user_id=invocation_config.user_id,
            project_id=invocation_config.project_id,
            widget_id=invocation_config.widget_id,
            operation=invocation_config.operation or agent_type,
            tags=build_prompt_tags(invocation_config, agent_type),
            template_vars=build_template_variables(invocation_config),
            artifact_type=invocation_config.artifact_type,  # ✅ Pass artifact_type for artifact-specific prompts
            agent_type=agent_type  # ✅ CRITICAL: Pass agent_type for agent-specific prompt loading
        )
        
        # Query for relevant prompt blocks
        blocks_response = await query_service.query_blocks(context)
        
        # LAW #2: Use attributes, not .get()
        if not blocks_response.success or not blocks_response.data:
            logger.warning(f"[PromptComposer] Query failed or no blocks found: {blocks_response.error}")
            return None
        
        # Generate tool instructions if tools are selected (for early injection)
        tool_instructions = None
        if invocation_config.selected_tools and len(invocation_config.selected_tools) > 0:
            tool_instructions = generate_tool_instructions(invocation_config.selected_tools)
        
        # Compose complete prompt from blocks with provider-specific sanitization
        # Pass tool_instructions for early injection (after platform blocks, before agent-specific blocks)
        composed_prompt = query_service.compose_prompt(
            blocks=blocks_response.data,
            context_vars=context.template_vars,
            provider=provider,  # Pass provider for Azure jailbreak filter protection
            tool_instructions=tool_instructions  # ✅ Pass tool instructions for early injection
        )
        
        # Add user input at the end (if it's a string)
        # NOTE: Avoid "---" separator and "USER INPUT:" label as they trigger
        # Azure's jailbreak filter (looks like instruction injection)
        if isinstance(user_input, str) and user_input:
            composed_prompt += f"\n\n{user_input}"
        
        # Return blocks used for tracking
        return composed_prompt, blocks_response.data
        
    except Exception as e:
        logger.error(f"[PromptComposer] Composition failed: {e}", exc_info=True)
        return None, []


def build_prompt_tags(invocation_config: Any, agent_type: str) -> List[str]:
    """
    Build tags for prompt query based on context.
    
    Args:
        invocation_config: AgentInvocationConfig with widget_config, operation
        agent_type: Agent type for fallback
        
    Returns:
        List of tags for prompt discovery
    """
    tags = []
    
    # Add operation/agent type as tag
    if invocation_config.operation:
        tags.append(invocation_config.operation)
    elif agent_type:
        tags.append(agent_type)
    
    # Add widget type if available
    if invocation_config.widget_config:
        widget_type = invocation_config.widget_config.get("widgetType")
        if widget_type:
            tags.append(widget_type)
    
    return tags


def generate_tool_instructions(toolkits: List[Any]) -> str:
    """
    Generate actionable tool usage instructions for LLM based on selected toolkits.
    
    Maps toolkit types to explicit, actionable instructions that instruct
    LLM to use tools BEFORE generating output.
    
    Args:
        toolkits: List of Toolkit instances selected for the agent
        
    Returns:
        Formatted instruction block string to inject into prompt
    """
    if not toolkits or len(toolkits) == 0:
        return ""
    
    instruction_parts = []
    instruction_parts.append("**AVAILABLE TOOLS:**")
    instruction_parts.append("")
    
    # Map toolkit types to actionable instructions
    for toolkit in toolkits:
        toolkit_type = type(toolkit).__name__
        
        if toolkit_type == "GoogleSearchTools":
            instruction_parts.append(
                "- **Google Search tools**: USE these tools to verify facts, gather current information, "
                "and research topics before generating your output."
            )
        elif toolkit_type == "GmailTools":
            # Future: Gmail tools (Phase 4 - requires credential management)
            instruction_parts.append(
                "- **Gmail tools**: USE these tools to fetch real email data from the user's inbox."
            )
        elif toolkit_type == "CalendarTools":
            # Future: Calendar tools (Phase 4 - requires credential management)
            instruction_parts.append(
                "- **Calendar tools**: USE these tools to check availability and schedule events."
            )
        else:
            # Generic fallback for unknown toolkit types
            toolkit_name = getattr(toolkit, 'name', toolkit_type)
            instruction_parts.append(
                f"- **{toolkit_name}**: USE these tools to assist with your task before generating output."
            )
    
    instruction_parts.append("")
    instruction_parts.append(
        "**CRITICAL:** You MUST use these tools BEFORE generating your output. "
        "Call tools first to gather information, then produce structured JSON."
    )
    
    return "\n".join(instruction_parts)


def build_template_variables(invocation_config: Any) -> Dict[str, Any]:
    """
    Build template variables for prompt substitution.
    
    Args:
        invocation_config: AgentInvocationConfig with template_context, widget_config
        
    Returns:
        Dictionary of variables for {{variable}} substitution
    """
    variables = {}
    
    # Include template_context if provided
    if invocation_config.template_context:
        variables.update(invocation_config.template_context)
    
    # Format widget config if available
    if invocation_config.widget_config:
        from app.services.prompt_formatters import PromptFormatters
        
        family_identity = invocation_config.widget_config.get("familyIdentity")
        agent_roster = invocation_config.widget_config.get("agentRoster", [])
        
        if family_identity:
            variables["family_identity"] = PromptFormatters.format_family_identity(
                family_identity, agent_roster
            )
    
    return variables

