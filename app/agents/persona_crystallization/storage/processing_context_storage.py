"""
Processing Context Storage for Persona Crystallization

Stores token dam processing metadata separately from traces using Convex backend.
Simple metadata storage for ProcessingContext objects.

# Processing context storage implementation completed
"""

import json
from typing import Dict, Any, Optional
from uuid import uuid4

from app.convex_toolkit.api.base import call_convex_api
from app.agents.persona_crystallization.utils.summary_integration_utils import ProcessingContext
from app.agents.persona_crystallization.utils.token_estimation_utils import TokenDistribution


async def store_processing_context(context: ProcessingContext) -> str:
    """
    Store processing context metadata in Convex.
    
    Args:
        context: ProcessingContext object with token dam metadata
        
    Returns:
        str: Unique context ID for retrieval
    """
    context_id = str(uuid4())
    context_data = {
        "context_id": context_id,
        "summary_context": context.summary_context,
        "message_context": context.message_context,
        "total_tokens": context.total_tokens,
        "summary_tokens": context.summary_tokens,
        "message_tokens": context.message_tokens,
        "token_distribution": {
            "summary_tokens": context.token_distribution.summary_tokens,
            "message_tokens": context.token_distribution.message_tokens,
            "total_tokens": context.token_distribution.total_tokens,
            "summary_percentage": context.token_distribution.summary_percentage,
            "message_percentage": context.token_distribution.message_percentage
        },
        "truncated": context.truncated,
        "truncation_info": context.truncation_info
    }
    
    await call_convex_api("api/persona/processing-context", method="POST", data=context_data)
    return context_id


async def get_processing_context(context_id: str) -> Optional[ProcessingContext]:
    """
    Retrieve processing context metadata from Convex.
    
    Args:
        context_id: Unique identifier for the context
        
    Returns:
        ProcessingContext: Retrieved context object or None if not found
    """
    response = await call_convex_api(f"api/persona/processing-context/{context_id}", method="GET")
    
    if not response.get("success") or not response.get("data"):
        return None
    
    data = response["data"]
    
    # Reconstruct TokenDistribution object
    token_dist_data = data["token_distribution"]
    token_distribution = TokenDistribution(
        summary_tokens=token_dist_data["summary_tokens"],
        message_tokens=token_dist_data["message_tokens"],
        total_tokens=token_dist_data["total_tokens"],
        summary_percentage=token_dist_data["summary_percentage"],
        message_percentage=token_dist_data["message_percentage"]
    )
    
    return ProcessingContext(
        summary_context=data["summary_context"],
        message_context=data["message_context"],
        total_tokens=data["total_tokens"],
        summary_tokens=data["summary_tokens"],
        message_tokens=data["message_tokens"],
        token_distribution=token_distribution,
        truncated=data["truncated"],
        truncation_info=data["truncation_info"]
    )


async def link_trace_to_context(trace_id: str, context_id: str) -> bool:
    """
    Link a trace ID to a processing context ID in metadata storage.
    
    Args:
        trace_id: Unique identifier for the trace
        context_id: Unique identifier for the processing context
        
    Returns:
        bool: True if linking successful, False otherwise
    """
    link_data = {
        "trace_id": trace_id,
        "context_id": context_id
    }
    
    response = await call_convex_api("api/persona/trace-context-link", method="POST", data=link_data)
    return response.get("success", False)
