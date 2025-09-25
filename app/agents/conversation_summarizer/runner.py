"""
Conversation Summarizer Agent Runner and Orchestration Logic.

Handles the execution of conversation summarization for real-time chat analysis,
including message processing, insight extraction, and summary generation.
"""

import logging
import traceback
from typing import Dict, Any, Optional, List
from datetime import datetime
import uuid

from agno.agent import Agent
from app.agents.conversation_summarizer.agent import (
    conversation_summarizer_agent,
    ConversationSummary
)


logger = logging.getLogger(__name__)


class ConversationSummarizerRunner:
    """Orchestrates the conversation summarization process."""
    
    def __init__(self):
        self.agent = conversation_summarizer_agent
    
    async def summarize_conversation_segment(
        self, 
        messages: List[Dict[str, str]], 
        segment_id: Optional[str] = None,
        previous_summary: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Summarize a segment of conversation messages.
        
        Args:
            messages: List of messages with 'role' and 'content' keys
            segment_id: Optional segment identifier
            previous_summary: Optional previous summary for context
            
        Returns:
            Dict containing the summary and metadata
        """
        try:
            if not segment_id:
                segment_id = str(uuid.uuid4())
            
            logger.info(f"Starting conversation summarization for segment: {segment_id}")
            
            # Prepare the conversation context
            conversation_context = self._prepare_conversation_context(
                messages, 
                segment_id,
                previous_summary
            )
            
            # Execute the agent
            logger.info("Executing conversation summarizer agent...")
            result = self.agent.run(
                input=f"Analyze this conversation segment and extract key insights:\n\n{conversation_context}",
                context={"segment_id": segment_id}
            )
            
            # Process and validate the result
            summary_data = self._process_agent_result(result)
            
            logger.info("Conversation summarization completed successfully")
            return {
                "success": True,
                "summary": summary_data,
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "segment_id": segment_id,
                    "message_count": len(messages),
                    "agent_version": "1.0.0"
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to summarize conversation segment: {str(e)}")
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "error": str(e),
                "metadata": {
                    "generated_at": datetime.now().isoformat(),
                    "segment_id": segment_id,
                    "agent_version": "1.0.0"
                }
            }
    
    def _prepare_conversation_context(
        self, 
        messages: List[Dict[str, str]], 
        segment_id: str,
        previous_summary: Optional[Dict[str, Any]]
    ) -> str:
        """Prepare the conversation context for the agent."""
        
        context_parts = []
        
        # Add segment information
        context_parts.append(f"CONVERSATION SEGMENT: {segment_id}")
        context_parts.append(f"MESSAGE COUNT: {len(messages)}")
        context_parts.append("")
        
        # Add previous summary context if available
        if previous_summary:
            context_parts.append("PREVIOUS CONTEXT:")
            context_parts.append(f"- Previous insights: {len(previous_summary.get('key_insights', []))}")
            context_parts.append(f"- Goal clarity: {previous_summary.get('goal_clarity', 'unknown')}")
            context_parts.append(f"- Working style hints: {', '.join(previous_summary.get('working_style_hints', []))}")
            context_parts.append("")
        
        # Add conversation messages
        context_parts.append("CONVERSATION MESSAGES:")
        for i, message in enumerate(messages, 1):
            role = message.get('role', 'unknown')
            content = message.get('content', '')
            timestamp = message.get('timestamp', '')
            context_parts.append(f"{i}. [{role.upper()}] {timestamp}: {content}")
        
        return "\n".join(context_parts)
    
    def _process_agent_result(self, result: Any) -> Dict[str, Any]:
        """Process and validate the agent result."""
        
        # Handle Agno v2.0 RunOutput object
        if hasattr(result, 'content') and hasattr(result, 'metadata'):
            # This is a RunOutput object from Agno v2.0
            logger.info(f"Processing Agno v2.0 RunOutput: content type={type(result.content)}")
            
            if isinstance(result.content, ConversationSummary):
                summary_data = result.content.dict()
            elif isinstance(result.content, dict):
                summary_data = result.content
            else:
                # Try to parse JSON if it's a string
                try:
                    import json
                    if isinstance(result.content, str):
                        summary_data = json.loads(result.content)
                    else:
                        summary_data = result.content
                except (json.JSONDecodeError, TypeError):
                    raise Exception("Failed to parse summary data from agent response")
        elif isinstance(result, ConversationSummary):
            # Convert Pydantic model to dict
            summary_data = result.dict()
        elif isinstance(result, dict):
            summary_data = result
        else:
            # Try to extract data from agent response
            summary_data = getattr(result, 'data', result)
            if not isinstance(summary_data, dict):
                raise ValueError(f"Unexpected result type: {type(result)}")
        
        # Validate required fields
        required_fields = [
            'segment_id', 'message_count', 'key_insights', 'summary'
        ]
        
        for field in required_fields:
            if field not in summary_data:
                raise ValueError(f"Missing required field: {field}")
        
        # Ensure lists are properly formatted
        list_fields = [
            'key_insights', 'working_style_hints', 'collaboration_preferences',
            'time_preferences', 'complexity_indicators', 'next_questions'
        ]
        
        for field in list_fields:
            if field in summary_data and not isinstance(summary_data[field], list):
                summary_data[field] = []
        
        return summary_data


# Create a global instance for easy access
conversation_summarizer_runner = ConversationSummarizerRunner()


async def summarize_conversation_segment(
    messages: List[Dict[str, str]], 
    segment_id: Optional[str] = None,
    previous_summary: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Convenience function to summarize a conversation segment.
    
    Args:
        messages: List of messages with 'role' and 'content' keys
        segment_id: Optional segment identifier
        previous_summary: Optional previous summary for context
        
    Returns:
        Dict containing the summary and metadata
    """
    return await conversation_summarizer_runner.summarize_conversation_segment(
        messages=messages,
        segment_id=segment_id,
        previous_summary=previous_summary
    )
