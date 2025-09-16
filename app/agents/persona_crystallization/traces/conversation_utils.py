"""
Conversation Processing Utilities for Persona Crystallization System.

This module provides utilities for filtering, processing, and validating
conversation data for trace extraction.
"""

import sys
import json
from typing import List, Dict, Any, Union


def filter_user_messages(messages: List[Dict[str, Any]], min_message_length: int = 10) -> List[Dict[str, Any]]:
   # Properly filters user messages for psychological analysis
    """
    Filter messages to get only user messages suitable for analysis.
    
    Args:
        messages: List of conversation messages
        min_message_length: Minimum message length to analyze
        
    Returns:
        List of filtered user messages
    """
    user_messages = []
    
    for message in messages:
        # Check if it's a user message
        role = message.get('role', '').lower()
        if role not in ['user', 'human']:
            continue
            
        # Check message content
        content = message.get('content', '').strip()
        if len(content) < min_message_length:
            continue
            
        # Skip messages that are just commands or very generic
        if is_command_message(content):
            continue
            
        user_messages.append(message)
    
    return user_messages


def is_command_message(content: str) -> bool:
    # Command detection with appropriate sophistication for current use case
    """
    Check if a message is just a command and not suitable for psychological analysis.
    
    Args:
        content: Message content to check
        
    Returns:
        bool: True if message is a command
    """
    content_lower = content.lower().strip()
    
    # Commands and short responses
    command_patterns = [
        'help', 'hello', 'hi', 'thanks', 'thank you', 'ok', 'okay', 'yes', 'no',
        'delete', 'remove', 'save', 'update', 'create', '/help', '/start'
    ]
    
    return (
        len(content) < 20 and 
        any(pattern in content_lower for pattern in command_patterns)
    )


def calculate_conversation_size_mb(data: Any) -> float:
    """
    Calculate the approximate size of conversation data in MB.
    
    Args:
        data: Data to calculate size for
        
    Returns:
        float: Size in MB
    """
    try:
        if isinstance(data, str):
            return len(data.encode('utf-8')) / (1024 * 1024)
        elif isinstance(data, dict):
            return sys.getsizeof(json.dumps(data)) / (1024 * 1024)
        elif isinstance(data, list):
            total_size = 0
            for item in data:
                if isinstance(item, dict):
                    total_size += sys.getsizeof(json.dumps(item))
                else:
                    total_size += sys.getsizeof(str(item))
            return total_size / (1024 * 1024)
        else:
            return sys.getsizeof(str(data)) / (1024 * 1024)
    except Exception:
        return 0.0


def validate_and_truncate_conversation(
    conversation_data: Dict[str, Any],
    max_conversation_messages: int = 1000,
    max_conversation_size_mb: float = 10.0,
    max_message_size_kb: float = 50.0
) -> Dict[str, Any]:
    """
    Validate conversation data against size and processing limits.
    
    Args:
        conversation_data: Raw conversation data
        max_conversation_messages: Maximum number of messages
        max_conversation_size_mb: Maximum conversation size in MB
        max_message_size_kb: Maximum individual message size in KB
        
    Returns:
        Dict with validation results and potentially truncated data
    """

    # Balanced validation - not overly aggressive
    validation_result = {
        "valid": True,
        "truncated": False,
        "original_message_count": 0,
        "processed_message_count": 0,
        "original_size_mb": 0.0,
        "processed_size_mb": 0.0,
        "warnings": [],
        "conversation_data": conversation_data
    }
    
    try:
        messages = conversation_data.get('messages', [])
        validation_result["original_message_count"] = len(messages)
        validation_result["original_size_mb"] = calculate_conversation_size_mb(conversation_data)
        
        # Check overall conversation size
        if validation_result["original_size_mb"] > max_conversation_size_mb:
            validation_result["warnings"].append(
                f"Conversation size ({validation_result['original_size_mb']:.2f}MB) exceeds limit ({max_conversation_size_mb}MB)"
            )
        
        # Check message count
        if len(messages) > max_conversation_messages:
            validation_result["warnings"].append(
                f"Message count ({len(messages)}) exceeds limit ({max_conversation_messages})"
            )
            # Truncate to most recent messages
            messages = messages[-max_conversation_messages:]
            validation_result["truncated"] = True
            validation_result["processed_message_count"] = len(messages)
        else:
            validation_result["processed_message_count"] = len(messages)
        
        # Filter and validate individual messages
        valid_messages = []
        for i, message in enumerate(messages):
            try:
                content = message.get('content', '')
                message_size_kb = len(content.encode('utf-8')) / 1024
                
                # Skip oversized messages
                if message_size_kb > max_message_size_kb:
                    validation_result["warnings"].append(
                        f"Message {i} size ({message_size_kb:.2f}KB) exceeds limit ({max_message_size_kb}KB), skipping"
                    )
                    continue
                
                # Truncate content if necessary
                max_content_length = max_message_size_kb * 1024  # Convert KB to bytes roughly
                if len(content) > max_content_length:
                    message = {**message, 'content': content[:max_content_length] + '...'}
                    validation_result["warnings"].append(f"Message {i} content truncated")
                
                valid_messages.append(message)
                
            except Exception as e:
                validation_result["warnings"].append(f"Error processing message {i}: {str(e)}")
                continue
        
        # Update conversation data with validated messages
        processed_conversation = {**conversation_data, 'messages': valid_messages}
        validation_result["conversation_data"] = processed_conversation
        validation_result["processed_size_mb"] = calculate_conversation_size_mb(processed_conversation)
        
        # Final size check after processing
        if validation_result["processed_size_mb"] > max_conversation_size_mb:
            # Further truncate messages if still too large
            target_messages = int(len(valid_messages) * 0.7)  # Keep 70% of messages
            valid_messages = valid_messages[-target_messages:]
            processed_conversation = {**conversation_data, 'messages': valid_messages}
            validation_result["conversation_data"] = processed_conversation
            validation_result["processed_size_mb"] = calculate_conversation_size_mb(processed_conversation)
            validation_result["processed_message_count"] = len(valid_messages)
            validation_result["truncated"] = True
            validation_result["warnings"].append("Further truncated conversation due to size constraints")
        
        print(f"[ConversationUtils] Validation: {validation_result['original_message_count']} -> {validation_result['processed_message_count']} messages, {validation_result['original_size_mb']:.2f}MB -> {validation_result['processed_size_mb']:.2f}MB")
        
        return validation_result
        
    except Exception as e:
        print(f"[ConversationUtils] Error validating conversation: {str(e)}")
        validation_result["valid"] = False
        validation_result["warnings"].append(f"Validation error: {str(e)}")
        return validation_result
