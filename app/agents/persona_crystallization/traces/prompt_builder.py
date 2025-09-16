"""
Prompt building utilities for persona trace extraction.

This module contains functions for building prompts used in the trace extraction
process, following the established prompt patterns in the codebase.
"""

import logging
from typing import List, Dict, Any, Callable
from app.utility.util_functions import load_prompts

logger = logging.getLogger(__name__)


def build_extraction_prompt(
    batch: List[Dict[str, Any]], 
    full_messages: List[Dict[str, Any]], 
    standardize_timestamp: Callable
) -> str:
    """
    Build a prompt for trace extraction from conversation messages.
    
    Args:
        batch: Batch of user messages to analyze
        full_messages: Full conversation context
        standardize_timestamp: Function to standardize timestamps
        
    Returns:
        Formatted prompt string for LLM analysis
    """
    try:
        # Load the trace extraction prompts (description and instructions)
        prompts = load_prompts("trace_extraction")
        
        # Format conversation for analysis
        conversation_text = _format_conversation_for_analysis(full_messages, standardize_timestamp)
        
        # Format user messages to focus on
        user_messages_text = _format_user_messages(batch, standardize_timestamp)
        
        # Build the complete prompt
        prompt = f"""{prompts['instructions']}

## CONVERSATION CONTEXT
{conversation_text}

## USER MESSAGES TO ANALYZE
Focus your trace extraction on these specific user messages:

{user_messages_text}

## TASK
Extract 3-5 high-quality psychological traces from the user messages above. Use the conversation context to understand the setting, but focus your trace extraction specifically on authentic user expression. Remember to ignore AI responses unless the user directly agrees or disagrees with them.

Return your analysis in the specified JSON format."""

        return prompt
        
    except Exception as e:
        logger.error(f"Error building extraction prompt: {str(e)}")
        # Fallback to a basic prompt if file loading fails
        return _create_fallback_prompt(batch, full_messages, standardize_timestamp)


def _format_conversation_for_analysis(messages: List[Dict[str, Any]], standardize_timestamp: Callable) -> str:
    """Format the full conversation for context."""
    formatted_messages = []
    
    for i, msg in enumerate(messages):
        role = msg.get('role', 'unknown')
        content = msg.get('content', '').strip()
        timestamp = standardize_timestamp(msg.get('timestamp', 0))
        
        if content:
            role_label = "USER" if role == "user" else "ASSISTANT"
            formatted_messages.append(f"[{timestamp}] {role_label}: {content}")
    
    return "\n".join(formatted_messages)


def _format_user_messages(batch: List[Dict[str, Any]], standardize_timestamp: Callable) -> str:
    """Format the specific user messages to be analyzed."""
    formatted_messages = []
    
    for i, msg in enumerate(batch):
        content = msg.get('content', '').strip()
        timestamp = standardize_timestamp(msg.get('timestamp', 0))
        
        if content:
            formatted_messages.append(f"Message {i+1} [{timestamp}]: {content}")
    
    return "\n".join(formatted_messages)


def _create_fallback_prompt(
    batch: List[Dict[str, Any]], 
    full_messages: List[Dict[str, Any]], 
    standardize_timestamp: Callable
) -> str:
    """Create a fallback prompt if the main prompt template fails to load."""
    
    user_messages_text = _format_user_messages(batch, standardize_timestamp)
    
    return f"""Extract psychological traces from the following user messages. Focus on authentic user expression that reveals:

- Preferences and patterns
- Behaviors and habits  
- Goals and constraints
- Values and communication style
- Temporal preferences and emotional patterns

USER MESSAGES TO ANALYZE:
{user_messages_text}

Return 3-5 traces in JSON format with fields:
- trace_type (preference|behavior|goal|constraint|pattern|value|workflow|communication_style|temporal_preference|emotional_pattern)
- verbatim_quote (exact user words)
- extracted_insight (natural observation about the user)
- confidence (0.7-1.0)
- context (conversation summary)
- temporal_weight (0.0-1.0)
- preference_strength (0.0-1.0)
- linguistic_markers (array of strings)

JSON format:
{{
  "traces": [
    {{
      "trace_type": "pattern",
      "verbatim_quote": "exact user words",
      "extracted_insight": "natural observation",
      "confidence": 0.9,
      "context": "conversation summary",
      "temporal_weight": 0.8,
      "preference_strength": 0.9,
      "linguistic_markers": ["marker1", "marker2"]
    }}
  ]
}}"""
