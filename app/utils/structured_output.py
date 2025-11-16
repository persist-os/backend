"""
Centralized structured output extraction from Agno run_agent() results.

SSOT for extracting Pydantic models from agent results.
Handles all Agno variations: output_data, run_output.content, content.
"""

import logging
from typing import Any, Optional, Type, TypeVar
from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar('T', bound=BaseModel)


def get_structured_output(
    result: Any,
    expected_type: Type[T],
    fallback: Optional[T] = None
) -> Optional[T]:
    """
    Extract structured output from run_agent() result.
    
    Handles all Agno variations:
    - AgentInvocationResult.output_data (primary location when output_schema is used)
    - AgentInvocationResult.run_output.content (fallback location)
    - RunOutput.content (when RunOutput is passed directly)
    - RunOutput.output_data (if it exists)
    
    Args:
        result: AgentInvocationResult or RunOutput from run_agent()
        expected_type: Pydantic model type to extract (e.g., ChatResponse, OrchestratorDecision)
        fallback: Optional fallback value if extraction fails
        
    Returns:
        Pydantic model instance of expected_type or None
    """
    # Check result.output_data (AgentInvocationResult from run_agent)
    if hasattr(result, 'output_data') and result.output_data:
        if isinstance(result.output_data, expected_type):
            logger.debug(f"[get_structured_output] ✅ Found {expected_type.__name__} in result.output_data")
            return result.output_data
    
    # Check result.run_output.content (AgentInvocationResult.run_output)
    if hasattr(result, 'run_output') and hasattr(result.run_output, 'content'):
        content = result.run_output.content
        if isinstance(content, expected_type):
            logger.debug(f"[get_structured_output] ✅ Found {expected_type.__name__} in result.run_output.content")
            return content
    
    # Check result.content (RunOutput passed directly)
    if hasattr(result, 'content'):
        if isinstance(result.content, expected_type):
            logger.debug(f"[get_structured_output] ✅ Found {expected_type.__name__} in result.content")
            return result.content
    
    # Check result.output_data (RunOutput.output_data if it exists)
    # Note: This is a second check because RunOutput might have output_data attribute
    if hasattr(result, 'output_data') and result.output_data:
        if isinstance(result.output_data, expected_type):
            logger.debug(f"[get_structured_output] ✅ Found {expected_type.__name__} in result.output_data (RunOutput)")
            return result.output_data
    
    # No structured output found
    logger.debug(f"[get_structured_output] ⚠️ No {expected_type.__name__} found in result")
    return fallback

