"""
Utilities for handling Agno RunOutput objects consistently across the application.

Provides standardized functions for processing agent results following Agno v2.0 patterns.
"""

import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def extract_metrics_from_runoutput(result: Any) -> Optional[Dict[str, int]]:
    """
    Extract metrics (token counts) from Agno RunOutput objects.
    
    🔮 ORACLE PHASE 1: Metrics extraction based on discovered structure.
    
    Args:
        result: The RunOutput object from an Agno agent
        
    Returns:
        Dict with metrics if available, None otherwise:
        {
            'input_tokens': int,
            'output_tokens': int,
            'total_tokens': int
        }
    """
    try:
        # Check if result has metrics attribute (confirmed in Phase 1)
        if hasattr(result, 'metrics') and result.metrics:
            metrics = result.metrics
            
            # Extract token counts (structure confirmed: metrics.input_tokens, metrics.output_tokens)
            return {
                'input_tokens': getattr(metrics, 'input_tokens', 0),
                'output_tokens': getattr(metrics, 'output_tokens', 0),
                'total_tokens': getattr(metrics, 'total_tokens', 0),
            }
        
        return None
    
    except Exception as e:
        logger.debug(f"[ORACLE] Failed to extract metrics from RunOutput: {e}")
        return None


def extract_content_from_runoutput(result: Any, fallback_content: Optional[str] = None) -> str:
    """
    Extract content from Agno RunOutput objects with robust fallback handling.
    
    Handles ChatResponse Pydantic models, JSON strings, plain strings, and other types.
    Always returns a string - never returns Pydantic models.
    
    Args:
        result: The RunOutput object or content from an Agno agent
        fallback_content: Optional fallback content if extraction fails
        
    Returns:
        String content extracted from the result (always a string)
    """
    try:
        # Handle Agno v2.0 RunOutput object
        if hasattr(result, 'content'):
            logger.debug(f"Processing Agno RunOutput: content type={type(result.content)}")
            
            # CRITICAL: Check for ChatResponse Pydantic model first
            try:
                from app.models.chat_models import ChatResponse
                if isinstance(result.content, ChatResponse):
                    # Extract .content field from ChatResponse model
                    return str(result.content.content)
            except (ImportError, AttributeError):
                pass  # ChatResponse not available or not a ChatResponse
            
            # If content is already a string, check if it's JSON
            if isinstance(result.content, str):
                # CRITICAL: Check if string is JSON and extract content field
                if result.content.strip().startswith('{'):
                    try:
                        content_dict = json.loads(result.content)
                        if isinstance(content_dict, dict) and 'content' in content_dict:
                            # This is a structured output JSON - extract just the content
                            return str(content_dict['content'])
                    except (json.JSONDecodeError, ValueError, TypeError):
                        pass  # Not valid JSON, return as-is
                return result.content
            
            # If content is a dict, try to extract meaningful text
            elif isinstance(result.content, dict):
                # Look for common content fields
                for field in ['response', 'content', 'text', 'message']:
                    if field in result.content and result.content[field]:
                        return str(result.content[field])
                
                # If no specific fields, try to JSON serialize the dict
                try:
                    return json.dumps(result.content, indent=2)
                except (TypeError, ValueError):
                    return str(result.content)
            
            # If content is a Pydantic model (generic check), extract content field
            elif hasattr(result.content, 'model_dump'):
                try:
                    # Use model_dump() for Pydantic v2
                    content_dict = result.content.model_dump()
                    # Look for response/content fields first
                    for field in ['response', 'content', 'text', 'message']:
                        if field in content_dict and content_dict[field]:
                            return str(content_dict[field])
                    # Fall back to JSON representation
                    return json.dumps(content_dict, indent=2)
                except Exception:
                    # Fallback to dict() for Pydantic v1
                    try:
                        content_dict = result.content.dict()
                        for field in ['response', 'content', 'text', 'message']:
                            if field in content_dict and content_dict[field]:
                                return str(content_dict[field])
                        return json.dumps(content_dict, indent=2)
                    except Exception:
                        return str(result.content)
            
            # Legacy: If content has dict() method (Pydantic v1)
            elif hasattr(result.content, 'dict'):
                try:
                    content_dict = result.content.dict()
                    # Look for response/content fields first
                    for field in ['response', 'content', 'text', 'message']:
                        if field in content_dict and content_dict[field]:
                            return str(content_dict[field])
                    # Fall back to JSON representation
                    return json.dumps(content_dict, indent=2)
                except Exception:
                    return str(result.content)
            
            # For any other content type, convert to string
            else:
                return str(result.content)
        
        # If result is directly a ChatResponse Pydantic model
        try:
            from app.models.chat_models import ChatResponse
            if isinstance(result, ChatResponse):
                return str(result.content)
        except (ImportError, AttributeError):
            pass  # ChatResponse not available or not a ChatResponse
        
        # If result is directly a string, check if it's JSON
        if isinstance(result, str):
            # CRITICAL: Check if string is JSON and extract content field
            if result.strip().startswith('{'):
                try:
                    content_dict = json.loads(result)
                    if isinstance(content_dict, dict) and 'content' in content_dict:
                        # This is a structured output JSON - extract just the content
                        return str(content_dict['content'])
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass  # Not valid JSON, return as-is
            return result
        
        # If result is a dict
        if isinstance(result, dict):
            # Look for common content fields
            for field in ['response', 'content', 'text', 'message']:
                if field in result and result[field]:
                    return str(result[field])
            
            # Fall back to JSON representation
            try:
                return json.dumps(result, indent=2)
            except (TypeError, ValueError):
                return str(result)
        
        # If result is a Pydantic model (generic check)
        if hasattr(result, 'model_dump'):
            try:
                content_dict = result.model_dump()
                for field in ['response', 'content', 'text', 'message']:
                    if field in content_dict and content_dict[field]:
                        return str(content_dict[field])
                return json.dumps(content_dict, indent=2)
            except Exception:
                try:
                    content_dict = result.dict()
                    for field in ['response', 'content', 'text', 'message']:
                        if field in content_dict and content_dict[field]:
                            return str(content_dict[field])
                    return json.dumps(content_dict, indent=2)
                except Exception:
                    return str(result)
        
        # For any other type, convert to string
        return str(result)
    
    except Exception as e:
        logger.warning(f"Failed to extract content from RunOutput: {str(e)}")
        if fallback_content:
            return fallback_content
        return f"Content extraction failed: {str(e)}"


def process_agent_result_with_fallback(
    result: Any, 
    expected_type: Optional[type] = None,
    fallback_content: Optional[str] = None
) -> Dict[str, Any]:
    """
    Process agent result with comprehensive fallback handling.
    
    🔮 ORACLE PHASE 1: Now extracts and includes metrics.
    
    Args:
        result: The RunOutput object or content from an Agno agent
        expected_type: Optional expected type for the content
        fallback_content: Optional fallback content if processing fails
        
    Returns:
        Dict containing processed result with metadata (including metrics if available)
    """
    try:
        # Extract content
        content = extract_content_from_runoutput(result, fallback_content)
        
        # 🔮 ORACLE: Extract metrics
        metrics = extract_metrics_from_runoutput(result)
        
        # Determine result type and status
        result_type = "unknown"
        status = "success"
        
        if hasattr(result, 'content'):
            result_type = "runoutput"
        elif isinstance(result, str):
            result_type = "string"
        elif isinstance(result, dict):
            result_type = "dict"
        
        response = {
            "content": content,
            "status": status,
            "result_type": result_type,
            "original_type": str(type(result)),
            "processing_success": True
        }
        
        # Add metrics if available
        if metrics:
            response["metrics"] = metrics
            logger.debug(f"[ORACLE] Extracted metrics: {metrics['input_tokens']} in, {metrics['output_tokens']} out")
        
        return response
    
    except Exception as e:
        logger.error(f"Failed to process agent result: {str(e)}")
        return {
            "content": fallback_content or f"Processing failed: {str(e)}",
            "status": "error",
            "result_type": "error",
            "original_type": str(type(result)),
            "processing_success": False,
            "error": str(e)
        }


async def handle_agent_execution_safely(agent_callable, *args, **kwargs):
    """
    Safely execute an agent with proper async/sync handling.
    
    Args:
        agent_callable: The agent or method to call
        *args: Arguments to pass to the agent
        **kwargs: Keyword arguments to pass to the agent
        
    Returns:
        The result from the agent execution
    """
    try:
        import inspect
        
        # Execute the agent
        maybe_result = agent_callable(*args, **kwargs)
        
        # Handle both sync and async RunOutput
        try:
            result = await maybe_result if inspect.isawaitable(maybe_result) else maybe_result
        except TypeError:
            # Fallback if library returns non-awaitable RunOutput
            result = maybe_result
        
        return result
    
    except Exception as e:
        logger.error(f"Agent execution failed: {str(e)}")
        raise


def serialize_runoutput_for_measurement(run_output: Any) -> Optional[Dict[str, Any]]:
    """
    Serialize RunOutput object to JSON-serializable dict for lattice measurements.
    
    Used when emitting measurements that need to pass RunOutput data to post-action agents.
    The serialized data can be reconstructed using reconstruct_runoutput_from_dict().
    
    Args:
        run_output: RunOutput object from Agno agent execution
        
    Returns:
        JSON-serializable dict with RunOutput data, or None if run_output is None
    """
    if run_output is None:
        return None
    
    try:
        # Extract serializable data from RunOutput
        serialized = {
            "content": getattr(run_output, 'content', None),
            "messages": [
                {
                    "role": getattr(msg, 'role', None) if hasattr(msg, 'role') else None,
                    "content": getattr(msg, 'content', None) if hasattr(msg, 'content') else str(msg),
                }
                for msg in getattr(run_output, 'messages', [])
            ] if hasattr(run_output, 'messages') else [],
        }
        
        # Verify JSON serializability
        json.dumps(serialized)
        return serialized
    
    except Exception as e:
        logger.warning(f"[serialize_runoutput] Failed to serialize run_output: {e}, using minimal data")
        # Fallback: minimal serializable data
        return {
            "content": str(getattr(run_output, 'content', '')),
            "messages": [],
        }


def reconstruct_runoutput_from_dict(data: Optional[Dict[str, Any]]) -> Any:
    """
    Reconstruct a RunOutput-like object from serialized dict.
    
    Creates a simple object with .content attribute that post-actions can use.
    Compatible with get_structured_output() utility which checks result.content.
    
    Args:
        data: Serialized RunOutput dict from measurement payload
        
    Returns:
        Simple object with .content attribute (or None if data is None)
    """
    if data is None:
        return None
    
    # Create simple object with .content attribute
    # Post-actions use get_structured_output() which checks result.content
    class RunOutputWrapper:
        def __init__(self, content, messages=None):
            self.content = content
            self.messages = messages or []
    
    return RunOutputWrapper(
        content=data.get("content"),
        messages=data.get("messages", [])
    )
