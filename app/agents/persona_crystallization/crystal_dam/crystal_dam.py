"""
Crystal Dam Wrapper Module

This module provides a clean, well-documented interface to the Crystal Dam service.
The Crystal Dam accumulates user content and processes it in batches for shard generation.

The dam operates on two triggers:
1. Size threshold: Process when dam reaches max_items (default: 5)
2. Time threshold: Process after max_wait_seconds (default: 300 seconds / 5 minutes)

All operations are thread-safe and user-specific, with automatic cleanup and error handling.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Union
from app.agents.persona_crystallization.crystal_dam.crystal_dam_service import crystal_dam
from app.models.crystal_dam_models import ContentSource

logger = logging.getLogger(__name__)


async def add_content(
    user_id: str,
    content: str,
    source: Union[ContentSource, str],
    source_id: Optional[str] = None,
    metadata: Optional[Dict] = None
) -> bool:
    """
    Add content to the crystal dam for a specific user.
    
    The dam accumulates content until it reaches the size threshold (5 items) or
    time threshold (5 minutes), then automatically processes the batch to generate
    persona shards.
    
    Args:
        user_id (str): Unique identifier for the user
        content (str): The content to add to the dam. Must be at least 50 characters.
        source (Union[ContentSource, str]): Source type of the content.
            Can be 'chat', 'note', or 'conversation'
        source_id (Optional[str]): Optional identifier for the specific source
            (e.g., conversation_id, note_id). Defaults to None.
        metadata (Optional[Dict]): Additional metadata to store with the content.
            Defaults to None.
    
    Returns:
        bool: True if content was successfully added, False if rejected
            (e.g., content too short or empty)
    
    Raises:
        ValueError: If source is not a valid ContentSource value
        Exception: If there's an error during the add operation
    
    Example:
        >>> success = await add_content(
        ...     user_id="user123",
        ...     content="I love working on machine learning projects...",
        ...     source="chat",
        ...     source_id="conv_456",
        ...     metadata={"sentiment": "positive"}
        ... )
        >>> print(f"Content added: {success}")
    """
    try:
        # Convert string source to ContentSource enum if needed
        if isinstance(source, str):
            try:
                source = ContentSource(source.lower())
            except ValueError:
                raise ValueError(f"Invalid source '{source}'. Must be one of: {[s.value for s in ContentSource]}")
        
        return await crystal_dam.add_content(
            user_id=user_id,
            content=content,
            source=source,
            source_id=source_id,
            metadata=metadata
        )
    except Exception as e:
        logger.error(f"Error adding content for user {user_id}: {str(e)}")
        raise


async def force_process_user(user_id: str) -> bool:
    """
    Manually trigger processing for a user's crystal dam.
    
    This bypasses the normal size and time triggers to immediately process
    all accumulated content in the user's dam. Useful for testing or when
    immediate processing is needed.
    
    Args:
        user_id (str): Unique identifier for the user whose dam to process
    
    Returns:
        bool: True if content was processed, False if dam was empty
    
    Raises:
        Exception: If there's an error during processing
    
    Example:
        >>> processed = await force_process_user("user123")
        >>> if processed:
        ...     print("User's dam was processed successfully")
        ... else:
        ...     print("User's dam was empty")
    """
    try:
        return await crystal_dam.force_process_user(user_id)
    except Exception as e:
        logger.error(f"Error force processing user {user_id}: {str(e)}")
        raise


def get_dam_status(user_id: str) -> Dict:
    """
    Get the current status of a user's crystal dam.
    
    Provides information about the dam's current state including size,
    timer status, and processing state.
    
    Args:
        user_id (str): Unique identifier for the user
    
    Returns:
        Dict: Status information containing:
            - user_id (str): The user ID
            - dam_size (int): Number of items currently in the dam
            - has_timer (bool): Whether a time-based timer is active
            - oldest_content_age (Optional[float]): Age of oldest content in seconds
            - processing (bool): Whether the dam is currently being processed
    
    Example:
        >>> status = get_dam_status("user123")
        >>> print(f"Dam has {status['dam_size']} items")
        >>> if status['has_timer']:
        ...     print("Timer is active")
    """
    try:
        return crystal_dam.get_dam_status(user_id)
    except Exception as e:
        logger.error(f"Error getting dam status for user {user_id}: {str(e)}")
        raise


def get_system_stats() -> Dict:
    """
    Get overall system statistics for the crystal dam service.
    
    Provides aggregate information about the entire crystal dam system
    including total operations, active dams, and configuration.
    
    Returns:
        Dict: System statistics containing:
            - total_added (int): Total content items added across all users
            - total_processed (int): Total content items processed
            - total_batches (int): Total batches processed
            - active_dams (int): Number of users with non-empty dams
            - active_timers (int): Number of active time-based timers
            - config (Dict): Current configuration settings
    
    Example:
        >>> stats = get_system_stats()
        >>> print(f"Total items processed: {stats['total_processed']}")
        >>> print(f"Active dams: {stats['active_dams']}")
    """
    try:
        return crystal_dam.get_system_stats()
    except Exception as e:
        logger.error(f"Error getting system stats: {str(e)}")
        raise


def clear_user_dam(user_id: str) -> int:
    """
    Clear all content from a user's crystal dam.
    
    Removes all accumulated content and cancels any active timers for the user.
    This is useful for cleanup or when a user wants to reset their dam.
    
    Args:
        user_id (str): Unique identifier for the user
    
    Returns:
        int: Number of items that were cleared from the dam
    
    Example:
        >>> cleared_count = clear_user_dam("user123")
        >>> print(f"Cleared {cleared_count} items from dam")
    """
    try:
        return crystal_dam.clear_user_dam(user_id)
    except Exception as e:
        logger.error(f"Error clearing dam for user {user_id}: {str(e)}")
        raise


def get_dam_config() -> Dict:
    """
    Get the current configuration of the crystal dam service.
    
    Returns the configuration parameters that control dam behavior
    including thresholds and limits.
    
    Returns:
        Dict: Configuration settings containing:
            - max_items (int): Maximum items before size trigger (default: 5)
            - max_wait_seconds (int): Maximum wait time before time trigger (default: 300)
            - min_content_length (int): Minimum content length to accept (default: 50)
    
    Example:
        >>> config = get_dam_config()
        >>> print(f"Max items: {config['max_items']}")
        >>> print(f"Max wait: {config['max_wait_seconds']} seconds")
    """
    try:
        stats = crystal_dam.get_system_stats()
        return stats.get('config', {})
    except Exception as e:
        logger.error(f"Error getting dam config: {str(e)}")
        raise


# Convenience functions for common operations

async def add_chat_content(
    user_id: str,
    content: str,
    conversation_id: Optional[str] = None,
    metadata: Optional[Dict] = None
) -> bool:
    """
    Convenience function to add chat content to the crystal dam.
    
    Args:
        user_id (str): Unique identifier for the user
        content (str): The chat content to add
        conversation_id (Optional[str]): ID of the conversation. Defaults to None.
        metadata (Optional[Dict]): Additional metadata. Defaults to None.
    
    Returns:
        bool: True if content was successfully added, False if rejected
    
    Example:
        >>> success = await add_chat_content(
        ...     user_id="user123",
        ...     content="I think we should focus on the user experience...",
        ...     conversation_id="conv_789"
        ... )
    """
    
    print(f"[CrystalDam] Adding chat content for user {user_id}")
    print(f"[CrystalDam] Content: {content}")
    print(f"[CrystalDam] Conversation ID: {conversation_id}")
    print(f"[CrystalDam] Metadata: {metadata}")
    
    return await add_content(
        user_id=user_id,
        content=content,
        source=ContentSource.CHAT,
        source_id=conversation_id,
        metadata=metadata
    )


async def add_note_content(
    user_id: str,
    content: str,
    note_id: Optional[str] = None,
    metadata: Optional[Dict] = None
) -> bool:
    """
    Convenience function to add note content to the crystal dam.
    
    Args:
        user_id (str): Unique identifier for the user
        content (str): The note content to add
        note_id (Optional[str]): ID of the note. Defaults to None.
        metadata (Optional[Dict]): Additional metadata. Defaults to None.
    
    Returns:
        bool: True if content was successfully added, False if rejected
    
    Example:
        >>> success = await add_note_content(
        ...     user_id="user123",
        ...     content="Meeting notes: Discussed project timeline...",
        ...     note_id="note_456"
        ... )
    """
    
    print(f"[CrystalDam] Adding note content for user {user_id}")
    print(f"[CrystalDam] Content: {content}")
    print(f"[CrystalDam] Note ID: {note_id}")
    print(f"[CrystalDam] Metadata: {metadata}")
    
    return await add_content(
        user_id=user_id,
        content=content,
        source=ContentSource.NOTE,
        source_id=note_id,
        metadata=metadata
    )


def debug_dam_status(user_id: str = None) -> Dict:
    """
    Debug function to get detailed dam status for troubleshooting.
    
    Args:
        user_id (str, optional): Specific user to check. If None, returns all users.
    
    Returns:
        Dict: Detailed status information for debugging
    """
    try:
        if user_id:
            status = crystal_dam.get_dam_status(user_id)
            print(f"\n=== CRYSTAL DAM DEBUG STATUS FOR USER {user_id} ===")
            print(f"Dam size: {status['dam_size']}")
            print(f"Has timer: {status['has_timer']}")
            print(f"Processing: {status['processing']}")
            if status['oldest_content_age']:
                print(f"Oldest content age: {status['oldest_content_age']:.2f} seconds")
            
            if status.get('dam_items'):
                print(f"\nDam contents:")
                for i, item in enumerate(status['dam_items']):
                    print(f"  {i+1}. [{item['source']}] {item['content_preview']}")
            
            return status
        else:
            # Return system stats for all users
            stats = crystal_dam.get_system_stats()
            print(f"\n=== CRYSTAL DAM SYSTEM STATUS ===")
            print(f"Total added: {stats['total_added']}")
            print(f"Total processed: {stats['total_processed']}")
            print(f"Total batches: {stats['total_batches']}")
            print(f"Active dams: {stats['active_dams']}")
            print(f"Active timers: {stats['active_timers']}")
            print(f"Config: {stats['config']}")
            return stats
            
    except Exception as e:
        logger.error(f"Error in debug_dam_status: {str(e)}")
        return {"error": str(e)}


# Export the main functions for easy importing
__all__ = [
    'add_content',
    'force_process_user',
    'get_dam_status',
    'get_system_stats',
    'clear_user_dam',
    'get_dam_config',
    'add_chat_content',
    'add_note_content',
    'debug_dam_status',
]
