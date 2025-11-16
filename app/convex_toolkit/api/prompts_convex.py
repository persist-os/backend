"""
Convex Prompts API - Widget prompt storage and retrieval.

Follows CONVEX_SAVE_ABSOLUTE_LAW pattern:
- Uses ConvexResponse for all returns
- Proper error handling
- Field aliasing for camelCase/snake_case conversion
"""

import logging
from typing import Dict, Any, List, Optional

from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def create_widget_prompt(
    widget_id: str,
    operation: str,
    content: str,
    tags: List[str],
    user_id: str,
    tool: Optional[str] = None
) -> ConvexResponse[str]:
    """
    Create widget prompt in Convex.
    
    Args:
        widget_id: Widget ID (used as scopeId)
        operation: Operation type (e.g., "information_check", "planning")
        content: The actual prompt text
        tags: List of tags for discovery (e.g., ["widget", "content_planning", "information_check"])
        user_id: User who created the prompt
        tool: Optional single tool name (granular, e.g., "send_email", "search_web")
    
    Returns:
        ConvexResponse containing the created prompt ID
    """
    try:
        logger.info(
            f"[PromptConvex] Creating widget prompt: widget={widget_id}, operation={operation}, "
            f"tool={tool or 'none'}"
        )
        
        args = {
            "content": content,
            "type": "complete",
            "tags": tags,
            "scope": "widget",
            "scopeId": widget_id,
            "version": "1.0.0",
            "createdBy": user_id,
            "description": f"Widget prompt for {operation}"
        }
        
        # Add tool if provided (optional field)
        if tool is not None:
            args["tool"] = tool
        
        response = await call_convex_api(
            path="api/prompts/create",
            method="POST",
            args=args
        )
        
        unwrapped = unwrap_convex_response(response, context="create_widget_prompt")
        
        if unwrapped.success:
            logger.info(f"[PromptConvex] Created prompt: {unwrapped.data}")
        else:
            logger.error(f"[PromptConvex] Failed to create prompt: {unwrapped.error}")
        
        return unwrapped
        
    except Exception as e:
        logger.error(f"[PromptConvex] Exception creating widget prompt: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to create widget prompt: {str(e)}")


async def query_widget_prompts(
    widget_id: str,
    operation: Optional[str] = None
) -> ConvexResponse[List[Dict[str, Any]]]:
    """
    Query widget prompts from Convex.
    
    Args:
        widget_id: Widget ID to query prompts for
        operation: Optional operation filter (e.g., "information_check")
    
    Returns:
        ConvexResponse containing list of prompt objects
    """
    try:
        logger.info(f"[PromptConvex] Querying widget prompts: widget={widget_id}, operation={operation}")
        
        response = await call_convex_api(
            path="api/prompts/query/scope",
            method="POST",
            args={
                "scope": "widget",
                "scopeId": widget_id,
                "limit": 10
            }
        )
        
        unwrapped = unwrap_convex_response(response, context="query_widget_prompts")
        
        # Filter by operation if specified
        if unwrapped.success and unwrapped.data and operation:
            filtered_prompts = [
                prompt for prompt in unwrapped.data
                if operation in prompt.get("tags", [])
            ]
            logger.info(f"[PromptConvex] Found {len(filtered_prompts)} prompts for operation {operation}")
            return ConvexResponse(success=True, data=filtered_prompts)
        
        if unwrapped.success:
            logger.info(f"[PromptConvex] Found {len(unwrapped.data or [])} prompts")
        else:
            logger.warning(f"[PromptConvex] Query failed: {unwrapped.error}")
        
        return unwrapped
        
    except Exception as e:
        logger.error(f"[PromptConvex] Exception querying widget prompts: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to query widget prompts: {str(e)}")


async def update_prompt_effectiveness(
    prompt_id: str,
    execution_success: bool,
    usage_increment: Optional[int] = None
) -> ConvexResponse[bool]:
    """
    Update prompt learning metrics.
    
    Args:
        prompt_id: Prompt ID to update
        execution_success: Whether the execution using this prompt was successful (boolean)
        usage_increment: Optional usage count increment (defaults to 1 in Convex)
    
    Returns:
        ConvexResponse containing success boolean
        
    Note:
        Convex mutation calculates effectiveness and success_rate internally using
        exponential moving average (alpha = 0.1). Backend passes raw execution result only.
    """
    try:
        logger.info(f"[PromptConvex] Updating prompt effectiveness: prompt={prompt_id}, execution_success={execution_success}")
        
        args = {
            "promptId": prompt_id,
            "executionSuccess": execution_success
        }
        if usage_increment is not None:
            args["usageIncrement"] = usage_increment
        
        response = await call_convex_api(
            path="api/prompts/effectiveness",
            method="POST",
            args=args
        )
        
        unwrapped = unwrap_convex_response(response, context="update_prompt_effectiveness")
        
        if unwrapped.success:
            logger.info(f"[PromptConvex] Updated prompt effectiveness successfully")
        else:
            logger.warning(f"[PromptConvex] Failed to update effectiveness: {unwrapped.error}")
        
        return unwrapped
        
    except Exception as e:
        logger.error(f"[PromptConvex] Exception updating prompt effectiveness: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to update prompt effectiveness: {str(e)}")


async def increment_prompt_usage(
    prompt_id: str
) -> ConvexResponse[bool]:
    """
    Increment prompt usage count.
    
    Called each time a prompt is used for widget execution.
    
    Args:
        prompt_id: Prompt ID to increment
    
    Returns:
        ConvexResponse containing success boolean
    """
    try:
        logger.debug(f"[PromptConvex] Incrementing usage: prompt={prompt_id}")
        
        response = await call_convex_api(
            path="api/prompts/incrementUsage",
            method="POST",
            args={
                "promptId": prompt_id
            }
        )
        
        unwrapped = unwrap_convex_response(response, context="increment_prompt_usage")
        
        return unwrapped
        
    except Exception as e:
        logger.error(f"[PromptConvex] Exception incrementing usage: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed to increment usage: {str(e)}")

