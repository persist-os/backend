"""
Summary Integration Utilities for Persona Crystallization System.

This module provides utilities to format existing conversation summaries
for persona trace extraction context, integrating with the token dam system
to manage context windows intelligently.
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

from app.agents.persona_crystallization.utils.token_estimation_utils import (
    estimate_tokens_with_fallback, 
    TokenEstimation,
    TokenDistribution,
    calculate_token_distribution,
    get_token_limit
)

# Configure logging
logger = logging.getLogger(__name__)


@dataclass
class ConversationSummary:
    """
    Represents a conversation summary from the frontend Convex database.
    
    Mirrors the conversation_summaries table structure from heycontent-web/convex/schema.ts
    """
    userId: str
    projectId: Optional[str]
    segmentId: str
    messageCount: int
    keyInsights: List[Dict[str, Any]]  # insight_type, content, confidence, context, importance
    workingStyleHints: List[str]
    goalClarity: str  # unclear, emerging, clear, very_clear
    collaborationPreferences: List[str]
    timePreferences: List[str]
    complexityIndicators: List[str]
    emotionalTone: str
    nextQuestions: List[str]
    summary: str
    createdAt: float
    processedAt: float
    agentVersion: str


@dataclass
class Message:
    """
    Represents a conversation message.
    
    Compatible with ConversationMessage from project_fingerprint.py
    """
    role: str  # user, assistant, system
    content: str
    timestamp: Optional[float] = None


@dataclass
class ProcessingContext:
    """
    Represents the combined context for persona trace extraction.
    
    Attributes:
        summary_context: Formatted summary text
        message_context: Formatted recent messages
        total_tokens: Combined token count
        summary_tokens: Tokens used by summaries
        message_tokens: Tokens used by messages
        token_distribution: Detailed token breakdown
        truncated: Whether content was truncated to fit token limit
        truncation_info: Details about what was truncated
    """
    summary_context: str
    message_context: str
    total_tokens: int
    summary_tokens: int
    message_tokens: int
    token_distribution: TokenDistribution
    truncated: bool = False
    truncation_info: Optional[Dict[str, Any]] = None


def format_conversation_summaries(summaries: List[ConversationSummary]) -> str:
    """
    Format conversation summaries for persona trace extraction context.
    
    Creates a structured representation of conversation summaries that provides
    rich context for trace extraction while maintaining readability and
    emphasizing key psychological insights.
    
    Args:
        summaries: List of ConversationSummary objects to format
        
    Returns:
        Formatted string suitable for LLM context
    """
    if not summaries:
        return ""
    
    try:
        formatted_sections = []
        
        for i, summary in enumerate(summaries, 1):
            # Validate summary data
            if not isinstance(summary, ConversationSummary):
                logger.warning(f"Invalid summary type at index {i-1}, skipping")
                continue
            
            if not summary.summary or not summary.summary.strip():
                logger.warning(f"Empty summary content at index {i-1}, skipping")
                continue
            
            section_parts = [
                f"=== Conversation Summary {i} ===",
                f"Segment ID: {summary.segmentId}",
                f"Messages: {summary.messageCount}",
                f"Summary: {summary.summary.strip()}"
            ]
            
            # Add key insights if present
            if summary.keyInsights:
                insights_text = []
                for insight in summary.keyInsights:
                    if isinstance(insight, dict) and 'content' in insight:
                        insight_type = insight.get('insight_type', 'general')
                        importance = insight.get('importance', 'medium')
                        content = insight.get('content', '').strip()
                        if content:
                            insights_text.append(f"  • {insight_type.upper()} ({importance}): {content}")
                
                if insights_text:
                    section_parts.append("Key Insights:")
                    section_parts.extend(insights_text)
            
            # Add behavioral patterns
            if summary.workingStyleHints:
                working_style = [hint.strip() for hint in summary.workingStyleHints if hint.strip()]
                if working_style:
                    section_parts.append(f"Working Style: {', '.join(working_style)}")
            
            if summary.collaborationPreferences:
                collab_prefs = [pref.strip() for pref in summary.collaborationPreferences if pref.strip()]
                if collab_prefs:
                    section_parts.append(f"Collaboration Style: {', '.join(collab_prefs)}")
            
            if summary.timePreferences:
                time_prefs = [pref.strip() for pref in summary.timePreferences if pref.strip()]
                if time_prefs:
                    section_parts.append(f"Time Preferences: {', '.join(time_prefs)}")
            
            # Add goal clarity and emotional context
            if summary.goalClarity:
                section_parts.append(f"Goal Clarity: {summary.goalClarity}")
            
            if summary.emotionalTone:
                section_parts.append(f"Emotional Tone: {summary.emotionalTone}")
            
            # Add complexity indicators
            if summary.complexityIndicators:
                complexity = [ind.strip() for ind in summary.complexityIndicators if ind.strip()]
                if complexity:
                    section_parts.append(f"Complexity Indicators: {', '.join(complexity)}")
            
            formatted_sections.append('\n'.join(section_parts))
        
        if not formatted_sections:
            logger.warning("No valid summaries to format")
            return ""
        
        result = '\n\n'.join(formatted_sections)
        logger.debug(f"Formatted {len(formatted_sections)} conversation summaries")
        return result
        
    except Exception as e:
        logger.error(f"Error formatting conversation summaries: {str(e)}")
        return ""


def select_messages_for_token_limit(messages: List[Message], available_tokens: int) -> List[Message]:
    """
    Select messages that fit within the available token limit.
    
    Uses a sliding window approach, prioritizing recent messages
    and ensuring user messages are included when possible.
    
    Args:
        messages: List of Message objects to select from
        available_tokens: Maximum tokens available for messages
        
    Returns:
        List of selected messages that fit within token limit
    """
    if available_tokens <= 0:
        return []
    
    if not messages:
        return []
    
    try:
        # Start from the most recent messages and work backwards
        selected_messages = []
        current_tokens = 0
        
        # Reverse to start from most recent
        for message in reversed(messages):
            if not isinstance(message, Message):
                logger.warning("Invalid message type, skipping")
                continue
            
            if not message.content or not message.content.strip():
                continue
            
            # Estimate tokens for this message
            message_estimation = estimate_tokens_with_fallback(message.content)
            message_tokens = message_estimation.tokens
            
            # Check if adding this message would exceed the limit
            if current_tokens + message_tokens > available_tokens:
                # If we haven't selected any messages yet and this single message exceeds limit,
                # try to include a truncated version
                if not selected_messages and message_tokens > available_tokens:
                    truncated_content = _truncate_message_content(message.content, available_tokens)
                    if truncated_content:
                        truncated_message = Message(
                            role=message.role,
                            content=truncated_content,
                            timestamp=message.timestamp
                        )
                        selected_messages.append(truncated_message)
                        logger.debug(f"Included truncated message: {message_tokens} -> {available_tokens} tokens")
                break
            
            # Add message to selection
            selected_messages.append(message)
            current_tokens += message_tokens
            
            logger.debug(f"Selected message ({message.role}): {message_tokens} tokens, total: {current_tokens}")
        
        # Reverse back to chronological order
        selected_messages.reverse()
        
        logger.info(f"Selected {len(selected_messages)} messages using {current_tokens}/{available_tokens} tokens")
        return selected_messages
        
    except Exception as e:
        logger.error(f"Error selecting messages for token limit: {str(e)}")
        return []


def build_sliding_window_context(
    summaries: List[ConversationSummary],
    messages: List[Message],
    token_limit: Optional[int] = None
) -> ProcessingContext:
    """
    Build sliding window context combining summaries and recent messages.
    
    Intelligently allocates tokens between summaries and messages,
    ensuring rich context while respecting token limits.
    
    Args:
        summaries: List of conversation summaries
        messages: List of recent messages
        token_limit: Maximum tokens allowed (defaults to system limit)
        
    Returns:
        ProcessingContext with formatted content and token information
    """
    if token_limit is None:
        token_limit = get_token_limit()
    
    try:
        # Format summaries
        summary_context = format_conversation_summaries(summaries)
        
        # Calculate token distribution
        message_strings = [msg.content for msg in messages if isinstance(msg, Message) and msg.content]
        token_distribution = calculate_token_distribution(summary_context, message_strings)
        
        # Check if we're within token limit
        if token_distribution.total_tokens <= token_limit:
            # Everything fits, format messages normally
            message_context = _format_messages(messages)
            
            return ProcessingContext(
                summary_context=summary_context,
                message_context=message_context,
                total_tokens=token_distribution.total_tokens,
                summary_tokens=token_distribution.summary_tokens,
                message_tokens=sum(token_distribution.message_tokens),
                token_distribution=token_distribution,
                truncated=False
            )
        
        # Need to manage tokens - allocate intelligently
        summary_tokens = token_distribution.summary_tokens
        
        # Reserve at least 20% for messages, 80% max for summaries
        max_summary_tokens = int(token_limit * 0.8)
        min_message_tokens = int(token_limit * 0.2)
        
        if summary_tokens > max_summary_tokens:
            # Truncate summaries
            summary_context = _truncate_summary_content(summary_context, max_summary_tokens)
            available_for_messages = token_limit - max_summary_tokens
            logger.info(f"Truncated summaries to {max_summary_tokens} tokens")
        else:
            # Use actual summary tokens
            available_for_messages = token_limit - summary_tokens
        
        # Ensure minimum message allocation
        available_for_messages = max(available_for_messages, min_message_tokens)
        
        # Select messages that fit in available space
        selected_messages = select_messages_for_token_limit(messages, available_for_messages)
        message_context = _format_messages(selected_messages)
        
        # Recalculate final tokens
        final_summary_estimation = estimate_tokens_with_fallback(summary_context)
        final_message_estimation = estimate_tokens_with_fallback(message_context)
        
        truncation_info = {
            "original_total_tokens": token_distribution.total_tokens,
            "token_limit": token_limit,
            "summaries_truncated": summary_tokens > max_summary_tokens,
            "messages_selected": len(selected_messages),
            "messages_total": len(messages)
        }
        
        return ProcessingContext(
            summary_context=summary_context,
            message_context=message_context,
            total_tokens=final_summary_estimation.tokens + final_message_estimation.tokens,
            summary_tokens=final_summary_estimation.tokens,
            message_tokens=final_message_estimation.tokens,
            token_distribution=token_distribution,
            truncated=True,
            truncation_info=truncation_info
        )
        
    except Exception as e:
        logger.error(f"Error building sliding window context: {str(e)}")
        # Return empty context on error
        return ProcessingContext(
            summary_context="",
            message_context="",
            total_tokens=0,
            summary_tokens=0,
            message_tokens=0,
            token_distribution=TokenDistribution(summary_tokens=0, message_tokens=[]),
            truncated=False
        )


def _format_messages(messages: List[Message]) -> str:
    """Format messages for context inclusion."""
    if not messages:
        return ""
    
    try:
        formatted_messages = []
        
        for i, message in enumerate(messages):
            if not isinstance(message, Message):
                continue
            
            if not message.content or not message.content.strip():
                continue
            
            timestamp_info = ""
            if message.timestamp:
                timestamp_info = f" [{message.timestamp}]"
            
            formatted_messages.append(f"{message.role.upper()}{timestamp_info}: {message.content.strip()}")
        
        if not formatted_messages:
            return ""
        
        return "=== Recent Messages ===\n" + '\n'.join(formatted_messages)
        
    except Exception as e:
        logger.error(f"Error formatting messages: {str(e)}")
        return ""


def _truncate_summary_content(content: str, max_tokens: int) -> str:
    """Truncate summary content to fit within token limit."""
    if not content:
        return ""
    
    try:
        estimation = estimate_tokens_with_fallback(content)
        if estimation.tokens <= max_tokens:
            return content
        
        # Rough estimation: if we need to cut by X%, cut the string by X%
        ratio = max_tokens / estimation.tokens
        target_length = int(len(content) * ratio * 0.9)  # 90% buffer for safety
        
        if target_length <= 0:
            return ""
        
        truncated = content[:target_length] + "... [truncated]"
        logger.debug(f"Truncated summary: {estimation.tokens} -> ~{max_tokens} tokens")
        return truncated
        
    except Exception as e:
        logger.error(f"Error truncating summary content: {str(e)}")
        return content


def _truncate_message_content(content: str, max_tokens: int) -> str:
    """Truncate message content to fit within token limit."""
    if not content:
        return ""
    
    try:
        estimation = estimate_tokens_with_fallback(content)
        if estimation.tokens <= max_tokens:
            return content
        
        # For messages, be more conservative since they're user content
        ratio = max_tokens / estimation.tokens
        target_length = int(len(content) * ratio * 0.8)  # 80% buffer for safety
        
        if target_length <= 10:  # Don't create tiny truncated messages
            return ""
        
        truncated = content[:target_length] + "..."
        return truncated
        
    except Exception as e:
        logger.error(f"Error truncating message content: {str(e)}")
        return content


def validate_summary_data(summary_data: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate conversation summary data structure.
    
    Args:
        summary_data: Dictionary containing summary data
        
    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []
    
    try:
        required_fields = [
            'userId', 'segmentId', 'messageCount', 'summary'
        ]
        
        for field in required_fields:
            if field not in summary_data:
                errors.append(f"Missing required field: {field}")
            elif not summary_data[field]:
                errors.append(f"Empty required field: {field}")
        
        # Validate data types
        if 'messageCount' in summary_data:
            if not isinstance(summary_data['messageCount'], int) or summary_data['messageCount'] < 0:
                errors.append("messageCount must be a non-negative integer")
        
        if 'keyInsights' in summary_data:
            if not isinstance(summary_data['keyInsights'], list):
                errors.append("keyInsights must be a list")
            else:
                for i, insight in enumerate(summary_data['keyInsights']):
                    if not isinstance(insight, dict):
                        errors.append(f"keyInsights[{i}] must be a dictionary")
                    elif 'content' not in insight:
                        errors.append(f"keyInsights[{i}] missing 'content' field")
        
        # Validate list fields
        list_fields = [
            'workingStyleHints', 'collaborationPreferences', 
            'timePreferences', 'complexityIndicators', 'nextQuestions'
        ]
        
        for field in list_fields:
            if field in summary_data and not isinstance(summary_data[field], list):
                errors.append(f"{field} must be a list")
        
        return len(errors) == 0, errors
        
    except Exception as e:
        logger.error(f"Error validating summary data: {str(e)}")
        return False, [f"Validation error: {str(e)}"]


def create_conversation_summary_from_dict(data: Dict[str, Any]) -> Optional[ConversationSummary]:
    """
    Create ConversationSummary object from dictionary data.
    
    Args:
        data: Dictionary containing summary data
        
    Returns:
        ConversationSummary object or None if invalid
    """
    try:
        # Validate data first
        is_valid, errors = validate_summary_data(data)
        if not is_valid:
            logger.warning(f"Invalid summary data: {errors}")
            return None
        
        # Create ConversationSummary with defaults for optional fields
        return ConversationSummary(
            userId=data['userId'],
            projectId=data.get('projectId'),
            segmentId=data['segmentId'],
            messageCount=data['messageCount'],
            keyInsights=data.get('keyInsights', []),
            workingStyleHints=data.get('workingStyleHints', []),
            goalClarity=data.get('goalClarity', 'unclear'),
            collaborationPreferences=data.get('collaborationPreferences', []),
            timePreferences=data.get('timePreferences', []),
            complexityIndicators=data.get('complexityIndicators', []),
            emotionalTone=data.get('emotionalTone', 'neutral'),
            nextQuestions=data.get('nextQuestions', []),
            summary=data['summary'],
            createdAt=data.get('createdAt', 0.0),
            processedAt=data.get('processedAt', 0.0),
            agentVersion=data.get('agentVersion', 'unknown')
        )
        
    except Exception as e:
        logger.error(f"Error creating ConversationSummary from dict: {str(e)}")
        return None
