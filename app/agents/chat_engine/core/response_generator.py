"""
Response generation for chat agents.

Handles both streaming and non-streaming response generation.
"""

import json
import logging
from typing import AsyncIterator, Optional, Dict, List, Any
from app.utils.runoutput_utils import extract_content_from_runoutput

logger = logging.getLogger(__name__)


async def generate_response(
    agent,
    agent_input: str,
    processed_attachments: Optional[Dict[str, List[Any]]] = None
) -> str:
    """
    Generate non-streaming response.
    
    Args:
        agent: Configured chat agent
        agent_input: Formatted agent input
        processed_attachments: Optional processed file attachments
        
    Returns:
        Generated response content
    """
    # Generate response using the agent with multimodal content if available
    if processed_attachments:
        response = agent.run(
            input=agent_input,
            images=processed_attachments.get('images'),
            videos=processed_attachments.get('videos'),
            files=processed_attachments.get('files'),
            stream=False,
            add_to_memory=False
        )
    else:
        response = agent.run(
            input=agent_input,
            stream=False,
            add_to_memory=False
        )
    
    # Extract response content
    response_content = extract_content_from_runoutput(
        response, 
        fallback_content="I'm here to help! What would you like to discuss?"
    )
    
    return response_content


async def generate_streaming_response(
    agent,
    agent_input: str,
    processed_attachments: Optional[Dict[str, List[Any]]] = None
) -> AsyncIterator[str]:
    """
    Generate streaming response chunks.

    Args:
        agent: Configured chat agent
        agent_input: Formatted agent input
        processed_attachments: Optional processed file attachments

    Yields:
        SSE-formatted response chunks
    """
    logger.debug("[ResponseGenerator] Starting Agno streaming")

    if processed_attachments:
        stream = agent.arun(
            input=agent_input,
            images=processed_attachments.get('images'),
            videos=processed_attachments.get('videos'),
            files=processed_attachments.get('files'),
            stream=True,  # Enable streaming
            add_to_memory=False
        )
    else:
        stream = agent.arun(
            input=agent_input,
            stream=True,  # Enable streaming
            add_to_memory=False
        )

    # Stream chunks to client in real-time
    async for chunk in stream:
        if chunk:
            # Extract content from Agno chunk and format as proper JSON
            if hasattr(chunk, 'content') and chunk.content:
                # Format as proper SSE JSON
                chunk_json = json.dumps({
                    "type": "content",
                    "data": chunk.content
                })
                yield f"data: {chunk_json}\n\n"
            elif hasattr(chunk, 'event') and chunk.event:
                # Handle other events
                chunk_json = json.dumps({
                    "type": "event", 
                    "data": chunk.event
                })
                yield f"data: {chunk_json}\n\n"

    # Send completion signal
    yield "data: [DONE]\n\n"

    logger.debug("[ResponseGenerator] Streaming complete")
