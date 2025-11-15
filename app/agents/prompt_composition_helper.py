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
    
    Args:
        invocation_config: AgentInvocationConfig with project_id, widget_config, etc.
        agent_type: Agent type for fallback tag
        user_input: User's input to append to prompt
        provider: Optional provider for sanitization (azure, google, grok, aws)
        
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
            agent_type=agent_type,  # ✅ CRITICAL: Pass agent_type for agent-specific prompt loading
            widget_config=invocation_config.widget_config,  # ✅ CRITICAL: Pass widget_config so execution_type can be extracted
            tool_info=invocation_config.tool_info  # ✅ CRITICAL: Pass tool_info for tool-based prompt loading
        )
        
        # Query for relevant prompt blocks
        blocks_response = await query_service.query_blocks(context)
        
        # LAW #2: Use attributes, not .get()
        if not blocks_response.success or not blocks_response.data:
            logger.warning(f"[PromptComposer] Query failed or no blocks found: {blocks_response.error}")
            return None
        
        # Compose complete prompt from blocks with provider-specific sanitization
        composed_prompt = query_service.compose_prompt(
            blocks=blocks_response.data,
            context_vars=context.template_vars,
            provider=provider  # Pass provider for Azure jailbreak filter protection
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

